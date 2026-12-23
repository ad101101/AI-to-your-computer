"""
Things Steward tells you without being asked:
- "You've been at the computer for 1 hour. Might I suggest a short break?"
- "Your CPU is at 93 degrees, which is too hot."  (and the same for the GPU)
- The laptop battery is nearly empty, or the disk is nearly full.
- When he starts: that he's watching the temperatures, and that he can check files for viruses.
  Out loud the first time, after that as a short note in his window.

Everything is checked on this computer, so it's free and works offline. Change it by asking:
"remind me to take a break every 2 hours", "turn off break reminders", "turn off heat warnings",
"warn me when my CPU is over 95 degrees". Your choices are saved in suggestions.json.
"""
import json
import re
import shutil
import threading
import time
from pathlib import Path

import at_computer
import config
import cputemp
import gputemp
import safety
import timers
import virus_check
import window_link

FILE = Path(__file__).resolve().parent / "suggestions.json"

AWAY = 5 * 60  # not at the computer for this long counts as a break
TICK = 5  # seconds between looks at whether you're there
HEAT_EVERY = 120  # seconds between temperature checks
HEAT_AGAIN = 30  # a first hot reading is checked again after this, because short peaks are normal
CPU_RETRY = 30 * 60  # seconds before trying again when the CPU reading keeps failing
HEAT_QUIET = 30 * 60  # after a warning, don't repeat it for this long
OTHER_EVERY = 60  # seconds between battery and disk checks
CPU_SETUP_TRIES = 3  # how often to try again at a next start when the user said Yes but the setup failed
BATTERY_LOW = 15  # percent
DISK_LOW = 5  # GB

# steward.py sets this to a function that plays a chime and says the text out loud.
announce = print


# --------------------------------------------------------------- settings ---

_lock = threading.Lock()


def _load() -> dict:
    chosen = {"break_minutes": config.BREAK_MINUTES, "breaks": config.BREAK_MINUTES > 0, "heat": config.HEAT_WARNINGS,
              "cpu_limit": config.CPU_TOO_HOT, "gpu_limit": config.GPU_TOO_HOT, "other": config.OTHER_WARNINGS,
              "cpu_setup_tries": 0, "watching_said": False}
    chosen["break_minutes"] = chosen["break_minutes"] or 60  # for when they're switched on again
    try:
        saved = json.loads(FILE.read_text(encoding="utf-8"))
        chosen.update({k: v for k, v in saved.items() if k in chosen and isinstance(v, (int, float))})
    except (OSError, ValueError, AttributeError):
        pass
    return chosen


settings = _load()


def _change(**new):
    """Change settings and remember only what differs from config.py, so changes there keep working."""
    with _lock:
        settings.update(new)
        try:
            saved = json.loads(FILE.read_text(encoding="utf-8"))
            saved = saved if isinstance(saved, dict) else {}
        except (OSError, ValueError):
            saved = {}
        try:
            FILE.write_text(json.dumps({**saved, **new}, indent=1) + "\n", encoding="utf-8")
        except OSError as e:
            print(f"[suggestions] Couldn't save that for next time ({e}).")


# -------------------------------------------------------------- the checks ---

class Watcher:
    """Runs in the background. tick() is called every few seconds and says something when needed."""

    def __init__(self, now):
        self.last = now
        self.at_it = 0.0  # seconds at the computer since the last break
        self.next_break = None  # remind when at_it reaches this
        self.breaks_said = 0
        self.next_heat = now + 60  # not while Steward is still starting
        self.next_other = now + 60
        self.hot = {"CPU": 0, "GPU": 0}  # hot readings in a row
        self.quiet_until = {"CPU": 0.0, "GPU": 0.0}
        self.cpu_failures, self.cpu_wait = 0, 0.0
        self.battery_said = self.disk_said = False

    def tick(self, now):
        self.breaks(now)
        if now >= self.next_heat and settings["heat"]:
            self.heat(now)
        if now >= self.next_other and settings["other"]:
            self.next_other = now + OTHER_EVERY
            self.battery()
            self.disk()

    # ---- breaks ----
    def interval_changed(self):
        """A new time counts from now, so choosing a shorter one doesn't set off a reminder at once."""
        self.next_break = self.at_it + settings["break_minutes"] * 60

    def breaks(self, now):
        passed, self.last = max(0.0, now - self.last), now
        idle = at_computer.idle_seconds()
        # A long gap means the computer was asleep.
        if passed >= AWAY or (idle >= AWAY and not at_computer.watching()):
            self.at_it, self.next_break = 0.0, None
            return
        self.at_it += passed
        if self.next_break is None:
            self.interval_changed()
        if not settings["breaks"] or self.at_it < self.next_break:
            return
        if idle >= 60 and not at_computer.watching():
            return  # maybe just left: wait and see
        self.next_break = self.at_it + settings["break_minutes"] * 60
        ideas = ("Might I suggest a short break? A stretch and a glass of water would do nicely.",
                 "Perhaps a short walk? The computer will still be here when you return.",
                 "Do rest your eyes for a few minutes. I'll mind the computer.")
        announce(f"You've been at the computer for {self.how_long()}, {config.YOUR_TITLE}. "
                 + ideas[self.breaks_said % len(ideas)])
        self.breaks_said += 1
        if self.breaks_said == 1:
            _note('Want a different time? Say "remind me to take a break every 2 hours", or "turn off break reminders".')

    def how_long(self) -> str:
        minutes = round(self.at_it / 60)
        return timers.in_words((minutes if minutes < 10 else round(minutes / 5) * 5) * 60)

    # ---- heat ----
    def heat(self, now):
        self.next_heat = now + HEAT_EVERY
        for part, read in (("CPU", self.cpu), ("GPU", self.gpu)):
            degrees = read(now)
            if degrees is None or degrees < settings[f"{part.lower()}_limit"]:
                self.hot[part] = 0
                continue
            self.hot[part] += 1
            if self.hot[part] == 1:
                self.next_heat = now + HEAT_AGAIN
            elif now >= self.quiet_until[part]:
                self.quiet_until[part] = now + HEAT_QUIET
                announce(f"Your {part} is at {degrees:.0f} degrees Celsius, {config.YOUR_TITLE}, which is too hot. "
                         "I suggest closing any game or heavy program, and checking that the fans and air vents are clear.")

    def cpu(self, now):
        if now < self.cpu_wait:
            return None
        import tools  # here, because tools.py uses this file too
        try:
            degrees = tools.cpu_celsius()
            self.cpu_failures = 0
            return degrees
        except cputemp.NotSetUp:
            pass  # the user said No to setting it up
        except Exception as e:
            if not safety.PANIC.is_set():
                self.cpu_failures += 1
                print(f"[suggestions] Couldn't check the CPU temperature ({e})")
                if self.cpu_failures >= 3:  # don't keep trying every two minutes
                    self.cpu_failures, self.cpu_wait = 0, now + CPU_RETRY
        return None

    @staticmethod
    def gpu(now):
        return max(gputemp.read(), default=None)

    # ---- battery and disk ----
    def battery(self):
        try:
            import psutil
            battery = psutil.sensors_battery()
        except (ImportError, AttributeError, OSError):
            return
        if battery is None or battery.power_plugged is not False or battery.percent > BATTERY_LOW:
            self.battery_said = False
        elif not self.battery_said:
            self.battery_said = True
            announce(f"The battery is down to {battery.percent:.0f} percent, {config.YOUR_TITLE}. "
                     "Now would be a good time to plug in the charger.")

    def disk(self):
        free = shutil.disk_usage(Path.home()).free / 1024 ** 3
        if free < DISK_LOW and not self.disk_said:  # once each time Steward runs
            self.disk_said = True
            announce(f"Your disk is nearly full, {config.YOUR_TITLE}: about {free:.1f} gigabytes left. "
                     "Emptying the Recycle Bin or removing old downloads may help.")


def _note(text):
    """Something to read, not said out loud."""
    print(f"[tip] {text}")
    window_link.send("note", text=text)


_watcher = None


def start():
    global _watcher
    if _watcher is None:
        _watcher = Watcher(time.time())
        threading.Thread(target=_run, daemon=True).start()


def set_up_cpu():
    """Get the CPU heat warnings working on Windows. Windows asks the user for permission; a No is final."""
    if at_computer.SYSTEM != "Windows" or not settings["heat"] or settings["cpu_setup_tries"] >= CPU_SETUP_TRIES:
        return
    tries = settings["cpu_setup_tries"]

    def explain(text):
        _change(cpu_setup_tries=CPU_SETUP_TRIES)  # saved first, so closing Steward at the Windows box counts as a No too
        announce(text)

    try:
        if cputemp.set_up_for_warnings(explain):
            announce(f"All set, {config.YOUR_TITLE}. I'll tell you if your CPU gets too hot.")
    except cputemp.Declined:
        announce(f"Very good, {config.YOUR_TITLE}. I'll leave the CPU be, and I won't ask again.")
    except cputemp.TryLater as e:
        _change(cpu_setup_tries=tries + 1)
        print(f"[suggestions] {e}")
        announce(f"I couldn't set up the CPU temperature reader, {config.YOUR_TITLE}."
                 + (" I'll try again the next time I start." if tries + 1 < CPU_SETUP_TRIES else ""))
    except cputemp.Problem as e:
        if not safety.PANIC.is_set():
            announce(str(e))


def tell_watching():
    """Let the user know what he's looking after. Only what really works on this computer is mentioned."""
    now = time.time()
    temps = {"CPU": _watcher.cpu(now), "GPU": _watcher.gpu(now)} if settings["heat"] else {}
    temps = {part: degrees for part, degrees in temps.items() if degrees is not None}
    can_check = virus_check.available()
    ask = 'Ask me "is this file safe?" and I\'ll check it for viruses.'
    if not settings["watching_said"] and (temps or can_check):
        said = [f"I'm keeping an eye on how hot your {' and '.join(temps)} "
                f"{'get' if len(temps) > 1 else 'gets'}, and I'll tell you if it's too hot."] if temps else []
        announce(f"By the way, {config.YOUR_TITLE}. " + " ".join(said + [ask] * can_check))
        _change(watching_said=True)
        return
    notes = ["Watching your temperatures: " + ", ".join(f"{part} {degrees:.0f} °C" for part, degrees in temps.items())
             + ". I'll tell you if it gets too hot."] if temps else []
    if notes or can_check:
        _note(" ".join(notes + [ask] * can_check))


def _run():
    try:
        set_up_cpu()
    except Exception as e:  # the other suggestions work without it
        print(f"[suggestions] CPU setup: {type(e).__name__}: {e}")
    try:
        tell_watching()
    except Exception as e:
        print(f"[suggestions] {type(e).__name__}: {e}")
    while True:
        time.sleep(TICK)
        try:
            _watcher.tick(time.time())
        except Exception as e:  # one failed check mustn't stop the others
            print(f"[suggestions] {type(e).__name__}: {e}")


# --------------------------------------------------------------- the tool ---

def suggestion_settings(break_minutes=None, break_reminders=None, heat_warnings=None, cpu_limit=None, gpu_limit=None,
                        other_warnings=None):
    """Change any of the settings, then say what they are now."""
    new = {}
    if break_minutes is not None:
        if not 5 <= float(break_minutes) <= 720:
            return "Nothing was changed: break reminders can be anywhere from every 5 minutes to every 12 hours."
        new.update(break_minutes=float(break_minutes), breaks=True)
    for part, limit in (("CPU", cpu_limit), ("GPU", gpu_limit)):
        if limit is not None:
            if not 50 <= float(limit) <= 110:
                return f"Nothing was changed: the {part} limit can be from 50 to 110 degrees Celsius."
            new.update({f"{part.lower()}_limit": float(limit), "heat": True})
    for name, on in (("breaks", break_reminders), ("heat", heat_warnings), ("other", other_warnings)):
        if on is not None:
            new[name] = bool(on)
    if new:
        _change(**new)
        if _watcher and new.get("breaks"):
            _watcher.interval_changed()
    said = []
    if not new or "breaks" in new:
        said.append(f"Break reminders are on, every {timers.in_words(settings['break_minutes'] * 60)}."
                    if settings["breaks"] else "Break reminders are off.")
    if not new or "heat" in new:
        said.append(f"Heat warnings are on, from {settings['cpu_limit']:.0f} degrees for the CPU and "
                    f"{settings['gpu_limit']:.0f} for the GPU." if settings["heat"] else "Heat warnings are off.")
    if not new or "other" in new:
        said.append(f"Battery and disk warnings are {'on' if settings['other'] else 'off'}.")
    if not new and _watcher:
        said.append(f"The user has been at the computer for {timers.in_words(max(60, _watcher.at_it // 60 * 60))} without a break.")
    return " ".join(said)


def time_at_computer() -> str:
    minutes = _watcher.at_it // 60 if _watcher else 0
    return (f"You've been at the computer for {timers.in_words(minutes * 60)} without a break" if minutes
            else "You've only just sat down")


# ------------------------------------------- understanding without the AI ---

_T = rf"(?P<time>{timers._LENGTH})"
_BREAK = r"(?:take|have) (?:a |some )?(?:short |quick |little )?breaks?"
_EVERY = [re.compile(timers._START + p + r"(?: please| instead| from now on)*") for p in (
    rf"(?:remind|tell|ask|warn) me to {_BREAK} (?:every|each|after every) {_T}",
    rf"(?:remind|tell|ask|warn) me (?:every|each|after every) {_T} to {_BREAK}",
    rf"(?:set|change|make|put|move|give me) (?:the |my |a )?break reminders? (?:to |for |at |be )*(?:every |each )?{_T}",
)]
_TOPIC = (r"(?P<topic>breaks?|heat|temperature|overheating|cpu|gpu|cpu and gpu|battery|disk|battery and disk) "
          r"(?:reminders?|warnings?|alerts?|suggestions?)")
_OFF = [re.compile(timers._START + p + r"(?: please| now)*") for p in (
    rf"(?:turn|switch) off (?:the |my |all )*{_TOPIC}", rf"(?:turn|switch) (?:the |my |all )*{_TOPIC} off",
    rf"(?:stop|disable|no more|cancel) (?:the |my |all |with the )*{_TOPIC}",
    rf"(?:stop|don't|do not) (?:remind|tell|ask|nag)(?:ing)? me (?:to |about )(?:{_BREAK}|(?:taking )?(?:a )?(?P<topic>breaks?))(?: any ?more)?",
)]
_ON = [re.compile(timers._START + p + r"(?: please| again| now)*") for p in (
    rf"(?:turn|switch) (?:back )?on (?:the |my |all )*{_TOPIC}", rf"(?:turn|switch) (?:the |my |all )*{_TOPIC} (?:back )?on",
    rf"enable (?:the |my |all )*{_TOPIC}",
)]
_LIMIT = re.compile(
    timers._START + r"(?:warn|tell|alert) me (?:when|if|once) (?:the |my )?(?P<part>cpu|gpu|processor|graphics card)(?:'s)? "
    r"(?:is |gets |goes |hits |reaches |temperature )*(?:over |above |past |hotter than |to |at )?(?P<limit>\d+)"
    r"(?: degrees)?(?: celsius| c)?(?: please)?")
_HOW_LONG = re.compile(timers._START + r"(?:tell me )?how long have i been (?:sitting )?(?:on|at|using|in front of) "
                       r"(?:the |my |this )?(?:computer|pc|laptop)(?: now)?")


def understand(cmd: str):
    """What a simple request about these reminders asks for, as (tool, inputs). None if it isn't one."""
    t = re.sub(r"\b(every|each) (hour|minute)\b", r"\1 1 \2", timers._plain(cmd))
    for pattern in _EVERY:
        m = pattern.fullmatch(t)
        if m:
            return "suggestion_settings", {"break_minutes": timers.parse_duration(m["time"]) / 60}
    for patterns, on in ((_OFF, False), (_ON, True)):
        for pattern in patterns:
            m = pattern.fullmatch(t)
            if m:
                topic = m["topic"] or "break"
                which = ("break_reminders" if topic.startswith("break") else
                         "other_warnings" if topic.startswith(("battery", "disk")) else "heat_warnings")
                return "suggestion_settings", {which: on}
    m = _LIMIT.fullmatch(t)
    if m:
        return "suggestion_settings", {"cpu_limit" if m["part"] in ("cpu", "processor") else "gpu_limit": int(m["limit"])}
    if _HOW_LONG.fullmatch(t):
        return "time_at_computer", {}
    return None
