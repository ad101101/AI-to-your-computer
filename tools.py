"""
Steward's hands: the things he can actually do on your computer.

How it works:
1. TOOLS is a list of descriptions that we send to Claude, so it knows what it can ask for.
2. When Claude wants to do something, it replies with a "tool_use" naming one tool + inputs.
3. run_tool() below looks up the matching Python function and runs it.
4. Risky tools (delete, overwrite, pressing Enter) ask you first via safety.confirm().

To add a new ability: write a function, add a description to TOOLS, and add it to HANDLERS.
"""
import datetime
import os
import platform
import re
import shutil
import subprocess
import urllib.parse
import webbrowser
from pathlib import Path

import about_you
import browser_window
import chat_history
import config
import cputemp
import dictation
import gputemp
import my_calendar
import quick_answer
import places
import reader
import roblox
import safety
import screen
import sites
import suggestions
import timers
import turn_sound
import virus_check
import webpages
import word_app

SYSTEM = platform.system()  # "Windows", "Darwin" (Mac), or "Linux"


def _pyautogui():
    import pyautogui
    pyautogui.FAILSAFE = True  # slam the mouse into a screen corner to abort
    pyautogui.PAUSE = 0.05
    return pyautogui


# ---------------------------------------------------------------- helpers ---

def _safe_path(path: str) -> Path:
    """Turn a path into a full path, and refuse anything outside the allowed folders."""
    p = Path(os.path.expandvars(os.path.expanduser(path))).resolve()
    for folder in config.ALLOWED_FOLDERS:
        root = Path(os.path.expanduser(folder)).resolve()
        if p == root or root in p.parents:
            return p
    raise PermissionError(f"{p} is outside the folders I'm allowed to touch (see ALLOWED_FOLDERS in config.py).")


# ------------------------------------------------------- Windows app finder ---
# Windows keeps a list of every app in the Start menu, Microsoft Store apps included.
# We ask PowerShell for that list once, find the best match, and launch it the
# same way clicking it in the Start menu would.

_win_apps = None  # list of (name, app_id)

# Words people say that differ from the app's real name.
_ALIASES = {
    "chrome": "google chrome", "edge": "microsoft edge", "word": "word", "excel": "excel",
    "file explorer": "file explorer", "explorer": "file explorer", "files": "file explorer",
    "settings": "settings", "calculator": "calculator", "notepad": "notepad",
    "store": "microsoft store", "teams": "microsoft teams", "vs code": "visual studio code",
    "vscode": "visual studio code", "terminal": "terminal", "command prompt": "command prompt",
}


def _windows_app_list(refresh=False):
    global _win_apps
    if _win_apps is None or refresh:
        cmd = ["powershell", "-NoProfile", "-Command",
               "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
               "Get-StartApps | ForEach-Object { $_.Name + [char]9 + $_.AppID }"]
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                                 timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        except Exception as e:
            print(f"  [open_app] Could not read the Start menu list: {e}")
            out = ""
        _win_apps = [tuple(line.split("\t", 1)) for line in out.splitlines() if "\t" in line]
    return _win_apps


def _best_app_match(name, apps):
    """Pick the app whose name matches best. Returns (name, app_id) or None."""
    import difflib

    want = name.lower().strip()
    want = _ALIASES.get(want, want)
    names = [a[0].lower() for a in apps]
    for i, n in enumerate(names):  # 1. exact
        if n == want:
            return apps[i]
    starts = [i for i, n in enumerate(names) if n.startswith(want)]  # 2. "spotify" -> "Spotify Music"
    if starts:
        return apps[min(starts, key=lambda i: len(names[i]))]
    words = [i for i, n in enumerate(names) if want in n.split() or want in n]  # 3. "chrome" -> "Google Chrome"
    if words:
        return apps[min(words, key=lambda i: len(names[i]))]
    inside = [i for i, n in enumerate(names) if len(n) >= 4 and n in want]  # "spotify music" -> "Spotify"
    if inside:
        return apps[max(inside, key=lambda i: len(names[i]))]
    close = difflib.get_close_matches(want, names, n=1, cutoff=0.75)  # 4. small typos / mishearing
    return apps[names.index(close[0])] if close else None


def has_app(name):
    """Is an app with this name installed? (Only for telling "the Spotify app" from spotify.com.)"""
    want = name.lower().strip()
    if SYSTEM == "Windows":
        return any(n.lower() == want or n.lower().startswith(want + " ") for n, _ in _windows_app_list())
    if SYSTEM == "Darwin":
        return any((Path(d).expanduser() / f"{n}.app").exists()
                   for d in ("/Applications", "~/Applications") for n in (name, name.title()))
    return shutil.which(want.replace(" ", "-")) is not None


def _open_app_windows(name):
    match = _best_app_match(name, _windows_app_list())
    if match is None:
        match = _best_app_match(name, _windows_app_list(refresh=True))  # maybe it was just installed
    if match:
        app_name, app_id = match
        # Works for normal programs and Microsoft Store apps alike.
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app_id}"])
        return f"Opened {app_name}."
    # Last try: things Windows knows by command name (notepad, mspaint, calc, chrome...).
    if any(ch in name for ch in '&|<>^%"'):
        return f"Could not find an app called {name}."  # those symbols could run extra commands
    # No captured output here: the opened app would inherit the pipe and Steward would
    # wait until you closed it.
    r = subprocess.run(["cmd", "/c", "start", "", name], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=15,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode == 0:
        return f"Opened {name}."
    return f"Could not find an app called {name} in the Start menu. Is it installed?"


# ------------------------------------------------------------------ tools ---

def get_time():
    now = datetime.datetime.now()
    return now.strftime("It is %I:%M %p on %A, %d %B %Y.")


def open_app(name: str):
    if SYSTEM == "Darwin":
        r = subprocess.run(["open", "-a", name], capture_output=True, text=True)
        if r.returncode != 0:
            return f"Could not open {name}: {r.stderr.strip()}"
        return f"Opened {name}."
    if SYSTEM == "Windows":
        return _open_app_windows(name)
    # Linux
    exe = shutil.which(name.lower()) or shutil.which(name.lower().replace(" ", "-"))
    if exe:
        subprocess.Popen([exe], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return f"Opened {name}."
    r = subprocess.run(["gtk-launch", name.lower()], capture_output=True, text=True)
    return f"Opened {name}." if r.returncode == 0 else f"Could not find an app called {name}."


# Browsers Steward can open a page in by name. Windows: program name; Mac: app name;
# Linux: command names to try.
BROWSERS = {
    "chrome": ("chrome.exe", "Google Chrome", ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser"]),
    "edge": ("msedge.exe", "Microsoft Edge", ["microsoft-edge", "microsoft-edge-stable"]),
    "firefox": ("firefox.exe", "Firefox", ["firefox"]),
    "brave": ("brave.exe", "Brave Browser", ["brave-browser", "brave"]),
    "opera": ("opera.exe", "Opera", ["opera"]),
}
_BROWSER_WORDS = {"google chrome": "chrome", "chrome": "chrome", "chromium": "chrome",
                  "microsoft edge": "edge", "edge": "edge", "firefox": "firefox",
                  "mozilla firefox": "firefox", "brave": "brave", "opera": "opera"}


def _browser_key(name):
    n = (name or "").lower().replace("browser", "").strip()
    if n == "google":  # "open YouTube in Google" means Chrome
        return "chrome"
    return _BROWSER_WORDS.get(n) or next((k for w, k in _BROWSER_WORDS.items() if w in n), None)


def _windows_program_path(exe):
    """Where Windows says a program lives (the "App Paths" list installers fill in)."""
    import winreg
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(root, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}") as k:
                path = winreg.QueryValue(k, None).strip('"')
                if path and os.path.exists(path):
                    return path
        except OSError:
            pass
    return shutil.which(exe)


def _open_in_default(url):
    """Open url in the default browser. If Windows has no working default, try the ones we know."""
    if webbrowser.open(url):
        return f"Opened {url}"
    if SYSTEM == "Windows":
        for exe, mac_name, _ in BROWSERS.values():
            path = _windows_program_path(exe)
            if path:
                subprocess.Popen([path, url])
                return f"Opened {url} in {mac_name}"
    return f"Could not open {url}: no web browser answered."


_last_url = None  # the page opened most recently, for "no, on the browser behind you"


def _user_named(key):
    """Did the user's own words name this browser? The AI sometimes picks one by itself."""
    said = safety.current_command.lower()
    return any(re.search(rf"\b{re.escape(w)}\b", said) for w, k in _BROWSER_WORDS.items() if k == key) or (
        key == "chrome" and bool(re.search(r"\b(?:in|with|using) (?:my |the )?google\b(?! maps)", said)))


def _open_in_front_browser(url, key=None):
    """Open url as a new tab in the browser window you're using (Windows). With key: in that browser's
    front window. Returns None if there is no such window."""
    names = {exe: name for k, (exe, name, _) in BROWSERS.items() if key in (None, k)}
    found = browser_window.find(names)
    if not found:
        return None
    window, program = found
    browser_window.bring_to_front(window)
    subprocess.Popen([program, url])  # no shell, so odd characters in the link can't run anything
    return f"Opened {url} in {names[os.path.basename(program).lower()]}"


def _open_url(url, browser=None):
    """Open url in the browser the user named, else the browser window they're using, else the default one."""
    global _last_url
    _last_url = url
    webpages.note_opened()
    sites.note_opened(url, browser)
    key = _browser_key(browser)
    if SYSTEM == "Windows":
        if key and not _user_named(key):
            key = None
        result = _open_in_front_browser(url, key)
        if result:
            return result
    if key is None:  # none given, or the AI sent something like "default": use the normal browser
        return _open_in_default(url)
    exe, mac_name, linux_cmds = BROWSERS[key]
    if SYSTEM == "Windows":
        path = _windows_program_path(exe)
        if not path:
            return f"{mac_name} doesn't seem to be installed."
        subprocess.Popen([path, url])  # no shell, so odd characters in the link can't run anything
    elif SYSTEM == "Darwin":
        r = subprocess.run(["open", "-a", mac_name, url], capture_output=True, text=True)
        if r.returncode != 0:
            return f"{mac_name} doesn't seem to be installed."
    else:
        cmd = next((shutil.which(c) for c in linux_cmds if shutil.which(c)), None)
        if not cmd:
            return f"{mac_name} doesn't seem to be installed."
        subprocess.Popen([cmd, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return f"Opened {url} in {mac_name}"


_last_search = None  # (what was searched, which browser), so "open the top link" knows what you mean


def open_top_result(query: str = None, browser: str = None):
    """Open the first search result itself. Google won't jump straight to a result any more,
    so this uses DuckDuckGo's "!ducky" shortcut, which does."""
    if not query:
        if _last_search is None:
            return ("There is no Google search to open a result from. If results are showing on the screen, use use_screen; "
                    "otherwise ask the user what to look for.")
        query, last_browser = _last_search
        browser = browser or last_browser
    result = _open_url("https://duckduckgo.com/?q=" + urllib.parse.quote_plus("!ducky " + query), browser)
    return f"Opened the top result for: {query}" if result.startswith("Opened") else result


def search_web(query: str, browser: str = None):
    global _last_search
    _last_search = (query, browser)
    result = _open_url("https://www.google.com/search?q=" + urllib.parse.quote_plus(query), browser)
    return f"Opened a web search for: {query}" if result.startswith("Opened") else result


def search_site(query: str, site: str = "", browser: str = None):
    """Search inside a website, such as Google Maps or YouTube."""
    global _last_search
    now, now_browser = sites.open_now()
    name = sites.find(site) if site else now
    if name is None:
        return (f"I can't search {site or 'that site'} directly. Use use_screen to click its search box and type there. "
                f"The sites I can search directly are {', '.join(sites.SEARCHES)}.")
    result = _open_url(sites.link(name, query), browser or (now_browser if name == now else None))
    if not result.startswith("Opened"):
        return result
    _last_search = None  # "open the top result" now means these results, not an older Google search
    return f"Opened {name} showing the results for: {query}"


def open_website(url: str, browser: str = None):
    url = url.strip()
    if not url.lower().startswith(("http://", "https://")):
        if re.fullmatch(r"[A-Za-z0-9-]+", url) and url.lower() != "localhost":
            url += ".com"  # the AI sometimes sends just "google"
        url = "https://" + url
    parts = urllib.parse.urlsplit(url)
    if re.fullmatch(r"(?:www\.)?google\.[a-z.]+", parts.netloc.lower()) and parts.path == "/search":
        query = urllib.parse.parse_qs(parts.query).get("q")
        if query:  # the AI sometimes searches by opening a Google link
            global _last_search
            _last_search = (query[0], browser)
    return _open_url(url, browser)


def set_volume(level: int):
    level = max(0, min(100, int(level)))
    if SYSTEM == "Darwin":
        subprocess.run(["osascript", "-e", f"set volume output volume {level}"])
    elif SYSTEM == "Linux":
        if shutil.which("pactl"):
            subprocess.run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{level}%"])
        else:
            subprocess.run(["amixer", "-q", "sset", "Master", f"{level}%"])
    else:
        # Windows: each volume key press moves 2%. Go to zero, then step up.
        gui = _pyautogui()
        gui.press("volumedown", presses=50)
        gui.press("volumeup", presses=level // 2)
    return f"Volume set to {level}%."


def mute_toggle():
    if SYSTEM == "Darwin":
        muted = subprocess.run(["osascript", "-e", "output muted of (get volume settings)"],
                               capture_output=True, text=True).stdout.strip() == "true"
        subprocess.run(["osascript", "-e", f"set volume output muted {str(not muted).lower()}"])
    elif SYSTEM == "Linux":
        subprocess.run(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"])
    else:
        _pyautogui().press("volumemute")
    return "Toggled mute."


def list_files(folder: str = "~", pattern: str = "*"):
    p = _safe_path(folder)
    if ".." in pattern or pattern.startswith(("/", "\\")) or ":" in pattern:
        return "The pattern must stay inside the folder, e.g. '*.pdf'."
    if not p.is_dir():
        return f"{p} is not a folder."
    items = sorted(p.glob(pattern), key=lambda x: x.name.lower())[:60]
    lines = [("[folder] " if i.is_dir() else "") + i.name for i in items]
    return f"Contents of {p} ({len(lines)} shown):\n" + "\n".join(lines) if lines else f"{p} has nothing matching {pattern}."


def find_files(name_contains: str, folder: str = "~"):
    root = _safe_path(folder)
    hits = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and d not in ("node_modules", "AppData", "Library")]
        for f in filenames:
            if name_contains.lower() in f.lower():
                hits.append(os.path.join(dirpath, f))
                if len(hits) >= 20:
                    return "Found (first 20):\n" + "\n".join(hits)
        if safety.PANIC.is_set():
            break
    return "Found:\n" + "\n".join(hits) if hits else f"No files with '{name_contains}' in the name under {root}."


def open_file(path: str):
    p = _safe_path(path)
    if not p.exists():
        return f"{p} does not exist."
    if SYSTEM == "Windows":
        os.startfile(p)  # type: ignore[attr-defined]
    elif SYSTEM == "Darwin":
        subprocess.run(["open", str(p)])
    else:
        subprocess.Popen(["xdg-open", str(p)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return f"Opened {p}."


def _find_document(path: str):
    """The file to read, from a path, just a name ("history essay") or "latest pdf". Raises reader.Problem if it
    can't be found, or if several fit."""
    want = path.strip().strip("\"'")
    latest = re.fullmatch(r"(?:the |my )?(?:latest|newest|last) (pdf|file|download|document)", want.lower())
    if latest:
        home = Path.home()
        folders = [home / "Downloads"] if latest[1] == "download" else [
            base / name for base in (home, home / "OneDrive") for name in ("Downloads", "Desktop", "Documents")]
        types = {".pdf"} if latest[1] == "pdf" else reader.READABLE
        files = [f for folder in folders if folder.is_dir() for f in folder.iterdir() if f.suffix.lower() in types and f.is_file()]
        if not files:
            raise reader.Problem("There's no such file in the Downloads, Desktop or Documents folders.")
        return _safe_path(str(max(files, key=lambda f: f.stat().st_mtime)))
    if Path(os.path.expandvars(os.path.expanduser(want))).is_file():
        return _safe_path(want)

    # Not there (Windows often keeps the Desktop inside OneDrive, and the AI guesses folders), so look for the name.
    def plain(name):
        return re.sub(r"[\W_]+", " ", name.lower()).strip()

    name = re.split(r"[\\/]", want)[-1]
    stem, dot, ending = name.rpartition(".")
    if not dot or "." + ending.lower() not in reader.READABLE | reader.TEXT_TYPES:
        stem, ending = name, ""
    if not plain(stem):
        raise reader.Problem("Ask the user which file to read.")
    exact, close = [], []
    for allowed in config.ALLOWED_FOLDERS:
        for folder, inside, files in os.walk(_safe_path(allowed)):
            if safety.PANIC.is_set():
                raise reader.Problem("Stopped.")
            inside[:] = [d for d in inside if not d.startswith(".") and d not in ("node_modules", "AppData", "Library", "site-packages")]
            for f in files:
                f_stem, f_ending = os.path.splitext(f)
                if f_ending.lower() != "." + ending.lower() if ending else f_ending.lower() not in reader.READABLE:
                    continue
                if plain(f_stem) == plain(stem):
                    exact.append(Path(folder, f))
                elif plain(stem) in plain(f_stem):
                    close.append(Path(folder, f))
    found = exact or close
    if not found:
        raise reader.Problem(f"I couldn't find a PDF or text file called {name}.")
    if len(found) > 1:
        found.sort(key=lambda f: f.stat().st_mtime, reverse=True)
        raise reader.Problem("Several files fit. Ask the user which one, then call this again with its full path. Newest first:\n"
                             + "\n".join(map(str, found[:8])))
    return found[0]


def read_text_file(path: str, page: int = 1):
    try:
        return reader.for_ai(reader.load(_find_document(path)), int(page))
    except reader.Problem as e:
        return str(e)


can_speak = True  # steward.py sets this to False when he can only write


def read_file_aloud(path: str = "", page: int = None):
    """Get a file ready to be read out loud. steward.py starts the reading when the AI has finished its reply."""
    if not can_speak:
        return "Reading out loud isn't possible: there are no speakers, or the voice is off. Say so, and offer to open the file."
    try:
        doc = reader.load(_find_document(path)) if path.strip() else None
        return reader.choose(doc, None if page is None else int(page))
    except reader.Problem as e:
        return str(e)


def write_text_file(path: str, content: str):
    p = _safe_path(path)
    content = dictation.expand(content)
    if p.exists() and not safety.confirm(f"{p.name} already exists. Shall I overwrite it?", "overwrite", p.name):
        return "User declined. File left unchanged."
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")  # utf-8 so accents and symbols save on Windows too
    return f"Saved {p}."


def delete_file(path: str):
    p = _safe_path(path)
    if not p.exists():
        return f"{p} does not exist."
    if not safety.confirm(f"Shall I move {p.name} to the recycle bin?", "delete", p.name):
        return "User declined. Nothing was deleted."
    from send2trash import send2trash  # goes to Recycle Bin / Trash, so it can be undone
    send2trash(str(p))
    return f"Moved {p} to the recycle bin."


def type_text(text: str):
    if len(text) > 2000:
        return "That is too much to type in one go."
    text = dictation.tidy(text)  # after the check, because a long dictation may be longer
    if not screen.ready_to_type():
        return "Nothing was typed, because Steward's own window is in front. Ask the user to click where the text should go, then try again."
    in_docs = screen.in_google_docs()
    if in_docs:
        text = "\n".join(dictation.lines_for_docs(text))
    elif "\n" in text or "\r" in text:
        # A line break presses Enter, which can send a message: ask first.
        if not safety.confirm("That text has line breaks, which press Enter and might send something. Shall I type it?", "enter"):
            return "User declined. Nothing was typed."
        # Answering may have brought Steward's window to the front.
        if not screen.ready_to_type():
            return "Nothing was typed, because Steward's own window is in front. Ask the user to click where the text should go, then try again."
    window = screen.front_window()
    if not screen._type(_pyautogui(), text, new_line=("enter",),
                        still_there=lambda: screen.front_window() == window and (not in_docs or screen.in_google_docs())):
        return "Stopped part of the way: only some of the text was typed. Tell the user to check it."
    return "Typed the text."


# Names the AI sometimes uses that pyautogui doesn't know.
_KEY_NAMES = {"control": "ctrl", "windows": "win", "window": "win", "super": "win", "cmd": "command",
              "escape": "esc", "spacebar": "space", "page up": "pageup", "page down": "pagedown",
              "del": "delete", "arrowup": "up", "arrowdown": "down", "arrowleft": "left", "arrowright": "right"}


def press_keys(keys: list):
    if isinstance(keys, str):
        # The AI sometimes sends "ctrl+s" instead of ["ctrl", "s"]. Split it, or we'd press c, t, r, l...
        keys = [k for k in re.split(r"\s*\+\s*", keys.strip()) if k] if "+" in keys.strip("+ ") else [keys]
    keys = ["enter" if str(k) in ("\n", "\r", "\r\n") else str(k).strip().lower() for k in keys]
    keys = [_KEY_NAMES.get(k, k) for k in keys if k]
    if not keys:
        return "No keys were given."
    if any(k in ("enter", "return", "\n", "\r", "\r\n") for k in keys):
        if not safety.user_said_enter() and not (keys == ["enter"] and quick_answer.just_play()) and not safety.confirm("Pressing Enter might send or submit something. Shall I go ahead?", "enter"):
            return "User declined. Did not press the keys."
    gui = _pyautogui()
    if len(keys) == 1:
        gui.press(keys[0])
    else:
        gui.hotkey(*keys)
    return f"Pressed {'+'.join(keys)}."


# ------------------------------------------------------------ CPU checks ---

def _psutil():
    try:
        import psutil
        return psutil
    except ImportError:
        return None


def cpu_usage():
    """How busy the CPU is right now, as a percentage. Works everywhere with no extra apps."""
    ps = _psutil()
    if ps is None:
        return "I can't check that yet: the 'psutil' part isn't installed. Restart Steward to install it."
    procs = []
    for p in ps.process_iter(["name"]):
        try:
            p.cpu_percent(None)  # the first call starts each program's measurement
            procs.append(p)
        except (ps.NoSuchProcess, ps.AccessDenied):
            pass
    total = ps.cpu_percent(interval=1.0)  # measure everything for one second
    cores = ps.cpu_count() or 1
    text = f"The CPU is {total:.0f}% busy across {cores} cores."
    usage = []
    for p in procs:
        try:
            usage.append((p.cpu_percent(None) / cores, p.info["name"] or "?"))
        except (ps.NoSuchProcess, ps.AccessDenied):
            pass
    top = [f"{name.removesuffix('.exe')} ({pct:.0f}%)" for pct, name in sorted(usage, reverse=True)
           if pct >= 1 and name.lower() not in ("system idle process", "idle")][:3]
    if top:
        text += " Busiest programs: " + ", ".join(top) + "."
    return text


def _real_temps(temps):
    """Drop impossible values, and Intel's "Distance to TjMax" (how far from the limit, not a temperature)."""
    return [(n, v) for n, v in temps if 0 < v < 125 and "distance" not in n.lower()]


def _pick_cpu_temp(temps):
    """From a list of (name, celsius), pick the one that best means 'the CPU temperature'."""
    temps = _real_temps(temps)
    if not temps:
        return None, None
    for wanted in ("package", "tctl", "tdie", "core average", "cpu", "core max"):
        for n, v in temps:
            if wanted in n.lower():
                return n, v
    return max(temps, key=lambda t: t[1])


def _describe_temp(part, c, hottest=None):
    if c < 60:
        mood = "nice and cool"
    elif c < 80:
        mood = "warm, which is normal when it's working"
    elif c < 90:
        mood = "hot. Fine for games or heavy work, but worth keeping an eye on"
    else:
        mood = "very hot. Close heavy programs and check the fans and air vents"
    text = f"The {part} is at {c:.0f} degrees Celsius ({c * 9 / 5 + 32:.0f} Fahrenheit), {mood}."
    if hottest and hottest - c >= 5:
        text += f" The hottest core is at {hottest:.0f} C."
    return text


def cpu_temperature():
    """How hot the CPU is running."""
    if SYSTEM == "Windows":
        try:
            temps = cputemp.temperatures()
        except cputemp.Problem as e:
            return str(e)
        _, c = _pick_cpu_temp(temps)
        if c is None:
            return ("The temperature reader ran, but got no temperature from the CPU. If it was only just installed, "
                    "restart the computer and ask once more. If it's still empty, this CPU doesn't share it.")
        return _describe_temp("CPU", c, max(v for _, v in _real_temps(temps)))
    if _psutil() is None:
        return "I can't check that yet: the 'psutil' part isn't installed. Restart Steward to install it."
    if SYSTEM == "Mac":  # Apple keeps this private
        return "I can't read the CPU temperature on this computer. On a Mac, a free app like Stats can show it."
    temps = _system_cpu_temps()
    _, c = _pick_cpu_temp(temps)
    if c is None:
        return "This computer doesn't share a CPU temperature (try installing lm-sensors)."
    return _describe_temp("CPU", c, max(v for _, v in _real_temps(temps)))


def _system_cpu_temps():
    """[(sensor name, celsius)] from the system itself. Only Linux shares these."""
    reader = getattr(_psutil(), "sensors_temperatures", None)
    temps = []
    for group, entries in ((reader() if reader else None) or {}).items():
        if any(k in group.lower() for k in ("coretemp", "k10temp", "zenpower", "cpu", "acpitz")):
            temps += [(f"{group} {e.label or ''}", e.current) for e in entries]
    return temps


def cpu_celsius():
    """The CPU temperature for the heat warnings, or None if this computer doesn't share it. Never sets anything
    up: on Windows it raises cputemp.NotSetUp until the reader is there (see suggestions.py)."""
    return _pick_cpu_temp(cputemp.read() if SYSTEM == "Windows" else _system_cpu_temps())[1]


def gpu_temperature():
    """How hot the graphics card is running."""
    temps = gputemp.read()
    if not temps:
        return "This computer doesn't share the temperature of its graphics card."
    return _describe_temp("GPU", max(temps))


# ----------------------------------------------------------- What's playing ---
# Windows keeps track of whatever is playing (it's what shows above the volume slider).
# Spotify, and YouTube or Spotify inside a browser, all report the song there, so we just
# ask Windows. It's free, and nothing is recorded or sent anywhere.

_WIN_NOW_PLAYING = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = [WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
  $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
function Await($operation, $type) {
  $task = $asTask.MakeGenericMethod($type).Invoke($null, @($operation))
  if (-not $task.Wait(4000)) { throw 'Windows took too long to answer' }
  $task.Result
}
$managerType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType = WindowsRuntime]
$propsType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties, Windows.Media.Control, ContentType = WindowsRuntime]
$manager = Await ($managerType::RequestAsync()) $managerType
$sessions = @($manager.GetCurrentSession()) + @($manager.GetSessions())
foreach ($s in $sessions) {
  if ($null -eq $s) { continue }
  try {
    $info = Await ($s.TryGetMediaPropertiesAsync()) $propsType
    $parts = @([string]$s.GetPlaybackInfo().PlaybackStatus, $info.Title, $info.Artist)
    ($parts | ForEach-Object { ([string]$_) -replace '\s+', ' ' }) -join [char]9
  } catch { [Console]::Error.WriteLine($_) }
}
"""

# Mac: ask Spotify and Apple Music, but only if they're already open (so we never start them).
_MAC_NOW_PLAYING = """
if application "{app}" is running then
  tell application "{app}"
    if player state is stopped then return ""
    return (player state as text) & tab & (name of current track) & tab & (artist of current track)
  end tell
end if
"""


def _media_sessions():
    """Everything that is playing or paused, as (status, title, artist). None if this computer can't say."""
    if SYSTEM == "Windows":
        r = subprocess.run(["powershell", "-NoProfile", "-Command", _WIN_NOW_PLAYING],
                           capture_output=True, text=True, encoding="utf-8-sig", errors="replace", timeout=20,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        outputs = [r]
    elif SYSTEM == "Darwin":
        outputs = [subprocess.run(["osascript", "-e", _MAC_NOW_PLAYING.format(app=app)],
                                  capture_output=True, text=True, timeout=20) for app in ("Spotify", "Music")]
    else:
        if not shutil.which("playerctl"):
            return None
        outputs = [subprocess.run(["playerctl", "-a", "metadata", "--format", "{{status}}\t{{title}}\t{{artist}}"],
                                  capture_output=True, text=True, timeout=10)]
    sessions = []
    for r in outputs:
        for line in r.stdout.splitlines():
            parts = [x.strip() for x in line.split("\t")]
            if len(parts) == 3:
                sessions.append((parts[0].lower(), parts[1], parts[2]))
        if r.stderr.strip():
            print(f"  [now_playing] {r.stderr.strip()[:300]}")
    if not sessions and SYSTEM == "Windows" and outputs[0].returncode != 0:
        return None
    return sessions


def _song_name(title, artist):
    # YouTube calls artists things like "Mac Miller - Topic" or "MacMillerVEVO".
    artist = re.sub(r"\s*-\s*Topic$|\s*VEVO$", "", artist).strip()
    if not artist or artist.lower() in title.lower():
        return title
    return f"{title} by {artist}"


def now_playing():
    """The song (or video) playing on this computer right now."""
    sessions = _media_sessions()
    if sessions is None:
        if SYSTEM == "Linux":
            return "I can't see what's playing yet: this computer needs the free 'playerctl' program."
        return "I couldn't check what's playing just now."
    playing = [s for s in sessions if s[0] == "playing"]
    for _, title, artist in playing:
        if title:
            return f"You're listening to {_song_name(title, artist)}."
    if playing:
        return "Something is playing, but its player isn't sharing the name."
    for status, title, artist in sessions:
        if status == "paused" and title:
            return f"Nothing is playing right now, but {_song_name(title, artist)} is paused."
    if SYSTEM == "Darwin":
        return "I can't see anything playing. On a Mac I can only check the Spotify and Music apps, not the browser."
    return "I can't see anything playing right now."


def look_at_picture(question: str = "What is in this picture?", path: str = ""):
    """Look at a picture file and answer a question about it (the vision AI is in vision.py)."""
    import vision
    if not path or path.strip().lower() in ("last", "that picture", "the picture"):
        p = vision.last_picture
        if p is None:
            return ("No picture has been given yet. Tell the user to copy a picture and paste it into "
                    "this window with Ctrl+V (or press Add picture), or to ask about their latest screenshot.")
    elif path.strip().lower() in ("latest screenshot", "screenshot", "latest picture", "newest picture"):
        p = vision.newest_picture("screenshot" if "screenshot" in path.lower() else "any")
        if p is None:
            return "I couldn't find any screenshots or pictures on the Desktop, Downloads or Pictures folders."
    else:
        p = _safe_path(path)
        if not p.is_file():
            return f"{p} does not exist."
        if not vision.is_picture(p):
            return f"{p.name} isn't a picture file I can look at (jpg, png, webp, gif, bmp)."
    vision.last_picture = p
    return f"Picture: {p.name}. What it shows: {vision.look(p, question)}"


def check_for_viruses(path: str = ""):
    """Check a file or folder with the computer's own antivirus (the work is done in virus_check.py)."""
    wanted = path.strip().strip('"')
    if not wanted:  # "is this file safe?": the one selected in File Explorer, or else the newest download
        selected = virus_check.selected_files()
        if len(selected) > 1:
            return "Several files are selected, so ask the user which one to check: " + ", ".join(p.name for p in selected[:10])
        wanted = str(selected[0]) if selected else "latest download"
    if wanted.lower() in ("latest download", "newest download", "last download"):
        newest = virus_check.newest_download()
        if newest is None:
            return "There is no file in the Downloads folder. Ask the user which file to check."
        wanted = str(newest)
    elif not re.search(r"[\\/~]", wanted):  # only a name, like "setup.exe"
        found = virus_check.by_name(wanted)
        if len(found) > 1:
            return "There are several with that name, so ask the user which one to check: " + ", ".join(map(str, found))
        if not found:
            return f"There is no {wanted} in Downloads, Desktop or Documents. Use find_files to find it, then give the full path."
        wanted = str(found[0])
    p = _safe_path(wanted)
    if not p.exists():
        return f"{p} does not exist. If it was there a moment ago, the antivirus may already have removed it."
    return virus_check.check(p)


def ask_user_to_confirm(question: str):
    """Claude calls this before anything that sends, posts, buys, or can't be undone."""
    if safety.risks(question) <= {"send"} and re.search(r"\b(?:submit|enter|answer|play|game|guess)\b", question, re.I) \
            and not re.search(r"\b(?:e-?mail|messag\w*|post\w*|account|sign|send)\b", question, re.I) and quick_answer.just_play():
        return "Yes: the user asked you to play, so don't ask again about answers. Use answer_on_page."
    ok = safety.confirm(question)
    return "User said YES." if ok else "User said NO. Do not do it."


# ------------------------------------------------- descriptions for Claude ---

def _tool(name, description, properties=None, required=None):
    return {
        "name": name,
        "description": description,
        "input_schema": {
            "type": "object",
            "properties": properties or {},
            "required": required or [],
            "additionalProperties": False,
        },
    }


S = {"type": "string"}
TOOLS = [
    _tool("get_time", "Get the current local date and time."),
    _tool("open_app", "Open an application on the computer by its name, e.g. 'Spotify', 'Notepad', 'Google Chrome'.",
          {"name": S}, ["name"]),
    _tool("search_web", "Open a Google search. Set browser to use a specific one.",
          {"query": S, "browser": {"type": "string", "description": "chrome, edge, firefox, brave or opera. Only if the user named one. Leave out for the browser they have open."}},
          ["query"]),
    _tool("search_site", "Search inside a website and show its results: " + ", ".join(sites.SEARCHES) + ". Use this, not "
          "search_web, when the user names one of these or has just opened it. For places nearby use places_nearby, "
          "unless they ask for Google Maps: then search it for e.g. 'pizza restaurant near me'.",
          {"query": S, "site": {"type": "string", "description": "e.g. 'Google Maps'. Leave out for the site just opened."},
           "browser": {"type": "string", "description": "Leave out to keep the same browser."}}, ["query"]),
    _tool("open_top_result", "Open the first search result directly, e.g. for 'open the top link' or 'open the "
          "first result'. Leave query out to use the last search. Never press Enter or Tab to open a result.",
          {"query": S, "browser": {"type": "string", "description": "chrome, edge, firefox, brave or opera. Leave out to keep the same browser."}}),
    _tool("open_website", "Open a website, e.g. 'youtube.com' or a full link (for YouTube use "
          "https://www.youtube.com, for a YouTube search https://www.youtube.com/results?search_query=...). "
          "Set browser only when the user names one, e.g. 'in Chrome'. 'This browser' or 'the browser behind you' is the one it uses anyway.",
          {"url": S, "browser": {"type": "string", "description": "chrome, edge, firefox, brave or opera. Only if the user named one. Leave out for the browser they have open."}},
          ["url"]),
    _tool("set_volume", "Set the system volume, 0 to 100.",
          {"level": {"type": "integer", "minimum": 0, "maximum": 100}}, ["level"]),
    _tool("mute_toggle", "Mute or unmute the system sound."),
    _tool("list_files", "List what is inside a folder. Use '~' for the home folder, e.g. '~/Desktop' or '~/Documents'.",
          {"folder": S, "pattern": {"type": "string", "description": "Glob like '*.pdf'. Default '*'."}}, ["folder"]),
    _tool("find_files", "Search for files whose name contains some text, under a folder (default home).",
          {"name_contains": S, "folder": S}, ["name_contains"]),
    _tool("open_file", "Open a file with its default program.", {"path": S}, ["path"]),
    _tool("read_file_aloud", "Read a PDF or text file out loud to the user, word for word, however long it is. Use it when they "
          "want to hear a file: 'read me my history essay', 'read this PDF to me', 'start at page 5'. For 'this file' or 'this "
          "PDF' that's open, get its name with look_at_screen first. To answer a question about a file or sum it up, use read_text_file.",
          {"path": {"type": "string", "description": "A path, just the file's name, or 'latest pdf' or 'latest download'. "
                                                     "Leave out to carry on with the file read last."},
           "page": {"type": "integer", "description": "The page to start at. Only if the user said."}}),
    _tool("read_text_file", "See what a PDF or text file (txt, md, csv, code) says, to answer a question about it or sum it up. "
          "Long files come a few pages at a time.",
          {"path": {"type": "string", "description": "A path, just the file's name, or 'latest pdf' or 'latest download'."},
           "page": {"type": "integer", "description": "The page to start at. Default 1."}}, ["path"]),
    _tool("write_text_file", "Create or save a plain text file. Asks the user before overwriting.",
          {"path": S, "content": S}, ["path", "content"]),
    _tool("delete_file", "Move a file to the recycle bin. Always asks the user first.", {"path": S}, ["path"]),
    _tool("check_for_viruses", "Check a file or folder for viruses with the computer's own antivirus, for 'is this file safe?' "
          "or 'scan my Downloads'. It only looks: it never opens or deletes anything. Never call a file safe without it.",
          {"path": {"type": "string", "description": "A path, a file name, or 'latest download'. Leave out for 'this file'."}}),
    _tool("type_text", "Type text into whatever window is currently focused, as if on the keyboard. Also for writing in Google Docs.",
          {"text": S}, ["text"]),
    _tool("read_web_page", "See which boxes (text fields, choices, tick boxes) and buttons are on the web page showing "
          "in Chrome, on any website. Always call this before fill_web_page or press_web_button."),
    _tool("fill_web_page", "Write into boxes on the web page in Chrome, using the box numbers from read_web_page: an "
          "email's To, Subject and body, a form, a post, a comment. This never sends anything. For a choice, give the "
          "option's name; for a tick box or radio button, 'yes' or 'no'; for a date, YYYY-MM-DD.",
          {"boxes": {"type": "array", "items": {"type": "object", "properties": {"box": {"type": "integer"}, "text": S},
                                                "required": ["box", "text"], "additionalProperties": False}},
           "replace": {"type": "boolean", "description": "True to wipe what's already in a long text box, only if the "
                                                         "user asked to rewrite it. Default: write above it."}},
          ["boxes"]),
    _tool("press_web_button", "Press a button on the web page in Chrome, by its number from read_web_page, e.g. Compose, "
          "Next or Send. It asks the user by itself before anything that might send, post or buy, so do NOT call "
          "ask_user_to_confirm as well. Only press a sending button if the user asked for it to be sent.",
          {"button": {"type": "integer"}}, ["button"]),
    _tool("send_twitch_message", "Send a message in a Twitch channel's chat as the user, for 'go on Twitch and say hi in xqc's "
          "chat'. It opens the channel, types the message, asks the user once by itself, then sends, so do NOT call "
          "ask_user_to_confirm, open_website or use_screen as well.",
          {"message": {"type": "string", "description": "The exact words to send."},
           "channel": {"type": "string", "description": "The channel's name. Leave out for the Twitch channel already open."}},
          ["message"]),
    _tool("press_keys", "Press a key or a shortcut, e.g. ['ctrl','s'] or ['alt','tab'] or ['space'].",
          {"keys": {"type": "array", "items": S}}, ["keys"]),
    _tool("cpu_usage", "Check how busy the computer's CPU (processor) is right now, and which programs use it most."),
    _tool("cpu_temperature", "Check how hot the computer's CPU (processor) is running. The first time on "
          "Windows it sets itself up and tells the user what to click, so just call it."),
    _tool("gpu_temperature", "Check how hot the computer's GPU (graphics card) is running."),
    _tool("suggestion_settings", "See or change what Steward says without being asked: break reminders (repeated, after "
          "time at the computer), warnings when the CPU or GPU is too hot, and battery and disk warnings. Give only what "
          "the user wants changed, or nothing to see the settings. For a single reminder use set_timer.",
          {"break_minutes": {"type": "number", "description": "Minutes at the computer before each break reminder."},
           "break_reminders": {"type": "boolean"}, "heat_warnings": {"type": "boolean"},
           "cpu_limit": {"type": "number", "description": "Too hot from this many degrees Celsius."},
           "gpu_limit": {"type": "number", "description": "Too hot from this many degrees Celsius."},
           "other_warnings": {"type": "boolean", "description": "Battery and disk warnings."}}),
    _tool("turn_sound", "Switch the short ding on or off that Steward plays when it's the user's turn to talk.",
          {"on": {"type": "boolean"}}, ["on"]),
    _tool("now_playing", "Find out which song, music or video is playing on the computer right now (Spotify, YouTube, "
          "any browser or player). Use it whenever the user asks what they're listening to, what song this is, or "
          "who sings it. Never ask them for the title or a screenshot."),
    _tool("set_timer", "Set a timer or a reminder. Steward says out loud when the time is up, so don't wait for it. If the "
          "user gave no length, ask for it. For more time on a timer, cancel it and set a new one.",
          {"hours": {"type": "number"}, "minutes": {"type": "number"}, "seconds": {"type": "number"},
           "label": {"type": "string", "description": "What it's for, e.g. 'pasta' or 'call Mum'. Only if the user said."}}),
    _tool("check_timers", "See which timers are running and how much time is left."),
    _tool("cancel_timer", "Cancel a running timer.",
          {"which": {"type": "string", "description": "Its label or length, or 'all'. Leave out if only one is running."}}),
    _tool("places_nearby", "Find the nearest places of a kind or name (restaurants, shops, pharmacies, 'McDonald's') to tell the user, "
          "without opening a browser. It knows where they are, or tells you to ask.",
          {"what": {"type": "string", "description": "A short kind or name in English, e.g. 'pizza restaurants'"},
           "near": {"type": "string", "description": "A town or address, only if they named one. Leave out for near the user."}}, ["what"]),
    _tool("my_schedule", "Look in the user's own calendar: what they have on some day, when they're free, or when something is. "
          "You can only look: you can't add, change or delete events. For a reminder use set_timer.",
          {"day": {"type": "string", "description": "today, tomorrow, a weekday, 'this week', 'next week' or YYYY-MM-DD. Default today."},
           "days": {"type": "integer", "description": "How many days from there. Default 1."},
           "about": {"type": "string", "description": "A word from the event's name, e.g. 'dentist', to find when it is."}}),
    _tool("look_at_picture", "Look at a picture file and answer a question about it (what's in it, read its "
          "text, describe it). Leave path empty for the picture the user just gave you; use "
          "'latest screenshot' or 'latest picture' when they ask about their newest one; or give a file path.",
          {"question": S, "path": {"type": "string", "description": "Empty for the picture just given, "
                                   "'latest screenshot', 'latest picture', or a file path."}},
          ["question"]),
    _tool("work_in_word", "Read or edit the Microsoft Word document that's open, in the background: fix, rewrite, translate, add, "
          "fill in, highlight, bold, erase pen drawings and handwriting, or answer a question about it. Always use this for Word, never use_screen, type_text or "
          "press_keys. Give the whole job in one go, with every detail the user mentioned.",
          {"task": S}, ["task"]),
    _tool("use_screen", "Do a job by looking at the screen and using the mouse and keyboard, step by step, in any app or "
          "website: click, scroll, type, drag, change a setting, play a certain video, pick a search result. Use it when "
          "no other tool does the job. Give the whole job in one go, with every detail the user mentioned and how the "
          "result should look. It asks the user by itself before sending, buying or deleting.",
          {"task": S}, ["task"]),
    _tool("answer_on_page", "Work out the answer to the question, prompt or quiz on the page in front, type it in the page's box "
          "and submit it. It also presses the button to the next question, such as DESCEND. Always use this, never look_at_screen "
          "or use_screen, when they want something on the screen answered or solved, or a question game such as Krillion played.",
          {"how": {"type": "string", "enum": ["one", "all"], "description": "all = every question, to the end of the game or quiz"}}, ["how"]),
    _tool("play_roblox", "Play the Roblox game that's already open on the user's screen, with the mouse and keyboard. 'This', 'it' and "
          "'behind you' mean that game: never ask for its name, and don't use open_app or use_screen for playing.",
          {"goal": {"type": "string", "description": "What they want done in the game and for how long, in their words"}}),
    _tool("look_at_screen", "See what's on the user's screen right now and answer a question about it, without touching "
          "anything, e.g. 'what does this error mean?' or 'what am I looking at?'.",
          {"question": S}, ["question"]),
    _tool("past_chats", "Look up what you and the user said in earlier chats, for 'what did I ask you yesterday?' or when they "
          "mention something from before that you can't see in this conversation.",
          {"about": {"type": "string", "description": "A few key words. Leave out for the latest chats."},
           "day": {"type": "string", "description": "today, yesterday, a weekday or YYYY-MM-DD. Only if the user said."}}),
    _tool("about_user", "Save or forget something lasting about the user: a favourite, a like or dislike, a habit. Use it by yourself when they "
          "tell you one, such as 'I'm vegetarian' or 'I don't like rap'. Not for tasks, reminders, passwords or what a page or file says.",
          {"remember": {"type": "string", "description": "In the user's own words, starting with I or my: 'I like pepperoni'"},
           "forget": {"type": "string", "description": "A key word or two of what to forget"}}),
    _tool("ask_user_to_confirm",
          "Ask the user a yes/no question out loud and get their answer. You MUST use this before anything "
          "that sends a message or email, posts, buys or pays for something, or can't be undone. NEVER use it "
          "for harmless things like opening links, websites, apps or files, searching, volume or typing.",
          {"question": S}, ["question"]),
]

HANDLERS = {
    "get_time": get_time, "open_app": open_app, "search_web": search_web, "search_site": search_site, "open_website": open_website,
    "open_top_result": open_top_result,
    "set_volume": set_volume, "mute_toggle": mute_toggle, "list_files": list_files, "find_files": find_files,
    "open_file": open_file, "read_text_file": read_text_file, "read_file_aloud": read_file_aloud,
    "write_text_file": write_text_file,
    "delete_file": delete_file, "check_for_viruses": check_for_viruses, "type_text": type_text, "press_keys": press_keys,
    "read_web_page": webpages.read_web_page, "fill_web_page": webpages.fill_web_page,
    "press_web_button": webpages.press_web_button,
    "send_twitch_message": webpages.send_twitch_message,
    "cpu_usage": cpu_usage, "cpu_temperature": cpu_temperature, "gpu_temperature": gpu_temperature,
    "suggestion_settings": suggestions.suggestion_settings, "time_at_computer": suggestions.time_at_computer,
    "now_playing": now_playing, "turn_sound": turn_sound.turn_sound,
    "set_timer": timers.set_timer, "check_timers": timers.check_timers, "cancel_timer": timers.cancel_timer,
    "my_schedule": my_calendar.my_schedule, "places_nearby": places.places_nearby,
    "work_in_word": word_app.work_in_word,
    "use_screen": screen.use_screen, "look_at_screen": screen.look_at_screen,
    "answer_on_page": quick_answer.answer_on_page,
    "play_roblox": roblox.play_roblox,
    "past_chats": chat_history.past_chats, "about_user": about_you.about_user,
    "look_at_picture": look_at_picture, "ask_user_to_confirm": ask_user_to_confirm,
}


def run_tool(name: str, args: dict):
    """Run one tool. Returns (result_text, is_error)."""
    if safety.PANIC.is_set():
        return "Stopped by the user's panic stop.", True
    fn = HANDLERS.get(name)
    if fn is None:
        return f"Unknown tool {name}", True
    # Some AIs send optional inputs as null (e.g. "folder": null). Leave those out so the defaults apply.
    args = {k: v for k, v in (args or {}).items() if v is not None}
    print(f"  [tool] {name}({args})")
    try:
        result = str(fn(**args))
        about_you.notice_tool(name, result)
        return result, False
    except Exception as e:  # report the problem back to Claude instead of crashing
        return f"{type(e).__name__}: {e}", True
