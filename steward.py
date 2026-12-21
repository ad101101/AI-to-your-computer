"""
Steward, your voice butler. Start him with:

    python steward.py            # talk to him (say "Steward, ...")
    python steward.py --text     # type instead of talking (good for testing)
    python steward.py --text --quiet   # type, and he answers in text only

Panic stop: Ctrl+Shift+X (or say "stop", or Ctrl+C in this window).
"""
import argparse
import re
import sys
import time

import config
import my_name
import safety
from brain import make_brain


# "Hey Steward" is just calling him, not a command.
GREETINGS = {"", "hey", "hi", "hello", "ok", "okay", "yo", "oh", "um", "uh", "so"}


def find_command(heard: str):
    """If the wake word is in what was heard, return the command ('' if there isn't one). Else None.
    The command normally follows the name, but "What's 3 plus 3, Steward?" works too."""
    text = re.sub(r"[^\w\s']", " ", heard.lower())
    text = re.sub(r"\s+", " ", text).strip()
    for wake in config.WAKE_WORDS:
        m = re.search(rf"\b{re.escape(wake)}\b", text)
        if m:
            after = text[m.end():].strip()
            before = text[:m.start()].strip()
            if not after and before.endswith("shut down"):
                return "shut down steward"  # close Steward himself, not the computer
            return after or ("" if before in GREETINGS else before)
    return None


def listen_for(ears, seconds: float) -> str:
    """Listen for up to `seconds`. A cough or other noise that turns out not to be words
    doesn't end the wait early."""
    end = time.time() + seconds
    while (left := end - time.time()) > 0 and not safety.PANIC.is_set():
        heard = ears.listen(timeout=left)
        if heard:
            return heard
    return ""


def is_stop(cmd: str) -> bool:
    return re.sub(r"[^\w\s]", "", cmd.lower()).strip() in config.STOP_PHRASES


# "open chrome", "launch spotify please": done right away, no need to ask the AI.
QUICK_OPEN = re.compile(
    r"^(?:please |can you |could you )?(?:open|launch) (?:up )?(?:the |my )?"
    r"(.+?)(?: app| application| program)?(?: for me)?(?: please)?$")
NOT_AN_APP = re.compile(r"\.|/|\b(?:file|folder|website|site|page|tab|document|link|and|then|"
                        r"in|on|inside|with|using|at|to|for)\b")
# "open youtube in chrome", "open youtube on my google chrome": a site inside a browser.
SITE_IN_BROWSER = re.compile(r"^(?:please )?(?:open|launch|go to|show me) (?:up )?(?:the )?(.+?) "
                             r"(?:in|on|with|using) (?:my |the )?(.+?)(?: browser)?(?: please)?$")
SITES = {"youtube": "https://www.youtube.com", "google": "https://www.google.com",
         "gmail": "https://mail.google.com", "netflix": "https://www.netflix.com",
         "facebook": "https://www.facebook.com", "instagram": "https://www.instagram.com",
         "twitter": "https://x.com", "x": "https://x.com", "reddit": "https://www.reddit.com",
         "amazon": "https://www.amazon.com", "wikipedia": "https://www.wikipedia.org",
         "github": "https://github.com", "spotify": "https://open.spotify.com",
         "twitch": "https://www.twitch.tv", "google maps": "https://maps.google.com",
         "maps": "https://maps.google.com", "chatgpt": "https://chatgpt.com",
         "claude": "https://claude.ai", "outlook": "https://outlook.live.com",
         "tiktok": "https://www.tiktok.com", "discord": "https://discord.com/app"}


def quick_open(cmd: str):
    """Open an app straight away for simple "open X" commands. Returns the reply, or None
    if this isn't a simple app request (or the app wasn't found) so the AI should handle it."""
    text = re.sub(r"[^\w\s.'/-]", " ", cmd.lower())
    text = re.sub(r"\s+", " ", text).strip(" .")
    import tools
    m = SITE_IN_BROWSER.match(text)
    if m:
        site, browser = m.group(1), m.group(2)
        url = SITES.get(site) or (("https://" + site) if re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", site) else None)
        if url and tools._browser_key(browser):
            result, is_error = tools.run_tool("open_website", {"url": url, "browser": browser})
            if not is_error and result.startswith("Opened"):
                return f"Opened {site.title() if site in SITES else site} in {result.rsplit(' in ', 1)[1]}, sir."
        return None  # something else (a file, a song, an app setting): let the AI work it out
    m = QUICK_OPEN.match(text)
    if not m or NOT_AN_APP.search(m.group(1)):
        return None
    name = m.group(1)
    if tools.SYSTEM == "Windows" and tools._best_app_match(name, tools._windows_app_list()) is None:
        return None  # not in the Start menu: let the AI work out what was meant
    result, is_error = tools.run_tool("open_app", {"name": name})
    if is_error or not result.startswith("Opened "):
        return None
    return result.rstrip(".") + ", sir."


def picture_hint(cmd: str) -> str:
    """If a picture file was dragged into the window (or its path typed), remember it and
    tell the brain to look at it. "What's in this? C:\\...\\cat.jpg" -> a question about cat.jpg."""
    import vision
    found = vision.find_picture_in(cmd)
    if not found:
        return cmd
    path, question = found
    vision.last_picture = path
    print(f"[eyes] Picture received: {path}")
    question = re.sub(rf"^(?:{'|'.join(map(re.escape, config.WAKE_WORDS))})\b[\s,]*", "", question,
                      flags=re.I) or "Describe this picture."
    return f"{question}\n(The user just gave you a picture called {path.name}. Look at it with look_at_picture, path left empty.)"


def is_goodbye(cmd: str) -> bool:
    c = cmd.lower()
    return any(p in c for p in ("goodbye", "good bye", "shut down steward", "go to sleep"))


def main():
    parser = argparse.ArgumentParser(description="Steward, your voice butler")
    parser.add_argument("--text", action="store_true", help="type instead of speaking")
    parser.add_argument("--quiet", action="store_true", help="no spoken voice, text only")
    args = parser.parse_args()

    from voice import Ears, Mouth, TypedEars

    safety.start_panic_hotkey()
    mouth = Mouth(silent=args.quiet)
    ears = TypedEars() if args.text else Ears()
    brain = make_brain()
    if hasattr(brain, "on_wait"):
        brain.on_wait = mouth.say  # "One moment, sir" while Google is busy

    def ask_yes_no(question: str) -> bool:
        if safety.PANIC.is_set():
            return False  # a panic always means "no"
        mouth.say(question)
        answer = ears.listen(timeout=10)
        ok = safety.is_yes(answer)
        print(f"  [confirm] {'YES' if ok else 'NO'} ({answer!r})")
        return ok

    safety.set_confirm_function(ask_yes_no)

    def handle(cmd: str) -> bool:
        """Deal with one command. Returns False when Steward should shut down."""
        if is_goodbye(cmd):
            mouth.say(f"Very good, {config.YOUR_TITLE}. I'll be here if you need me.")
            return False
        new_name = my_name.CALL_ME.match(re.sub(r"[^\w\s'-]", " ", cmd.lower()).strip())
        if new_name and my_name.clean(new_name.group(1)):
            name = my_name.clean(new_name.group(1))
            my_name.use(name)
            mouth.say(f"Very good. From now on you are {name}.")
            return True
        if is_stop(cmd):
            brain.reset()
            mouth.say("Very good, sir.")
            return True
        cmd = picture_hint(cmd)
        reply = quick_open(cmd)
        if reply is None:
            print("[brain] Thinking...")
            try:
                reply = brain.think(cmd)
            except Exception as e:  # never let one bad answer crash Steward
                print(f"[brain error] {type(e).__name__}: {e}")
                brain.reset()
                reply = "Something went wrong on my end, sir. I've cleared my head; please try again."
        if safety.PANIC.is_set():
            brain.reset()
            safety.PANIC.clear()
            print("[safety] Panic stop handled. Steward is idle again.")
            mouth.say("Stopped, sir.")
            return True
        mouth.say(reply)
        return True

    my_name.ask_first_time(mouth, ears, listen_for)  # first start only: "What would you like me to call you?"

    if args.text:
        mouth.say(f"Good evening, {config.YOUR_TITLE}. What can I do for you?")
    else:
        mouth.say(f"Good evening, {config.YOUR_TITLE}. Just say my name when you need me.")
        print("[tip] Rather type? Just type your question and press Enter. Keys pressed while Steward talks are ignored.")

    try:
        while True:
            safety.PANIC.clear()
            heard = ears.listen()
            if not heard:
                continue

            # A dragged-in picture: spot it before the wake-word tidy-up below mangles the path.
            with_picture = picture_hint(heard) if (args.text or ears.last_typed) else heard
            if with_picture != heard:
                cmd = with_picture
            elif args.text:
                cmd = find_command(heard)
                cmd = heard if cmd is None else (cmd or heard)  # wake word optional when typing
            elif ears.last_typed:
                cmd = find_command(heard) or heard  # typed: no need to say "Steward"
            else:
                cmd = find_command(heard)
                if cmd is None:
                    print(f'[ears] Not answered, because it didn\'t include "{config.WAKE_WORDS[0].title()}". '
                          "Say my name first, or type it.")
                    continue  # not talking to Steward
                if cmd == "":
                    mouth.say("Yes, sir?")
                    cmd = listen_for(ears, 10)
                    if not cmd:
                        continue

            if not handle(cmd):
                break

            # Follow-up window: keep listening briefly without needing the wake word.
            while not args.text and config.FOLLOW_UP_SECONDS > 0:
                safety.PANIC.clear()
                follow = listen_for(ears, config.FOLLOW_UP_SECONDS)
                if not follow:
                    break
                after_wake = find_command(follow)
                if after_wake == "":  # just "Steward" on its own
                    mouth.say("Yes, sir?")
                    continue
                follow = after_wake if after_wake else follow
                if not handle(follow):
                    return
    except KeyboardInterrupt:
        print("\n[Ctrl+C] Steward signing off.")
        sys.exit(0)


if __name__ == "__main__":
    main()
