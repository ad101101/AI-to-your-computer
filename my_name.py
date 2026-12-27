"""
What Steward calls you.

The first time Steward starts, he asks what you'd like to be called and saves your
answer in my_name.txt (next to this file). After that he just uses it.
Change it any time by saying "Steward, call me Bruce", or delete my_name.txt to be asked again.

He mixes your name with "sir" or "ma'am". Nobody can tell from a name which one it should be, so he asks
that on the first start too. Change it with "change sir to ma'am", "call me sir" or "don't call me sir".
"""
import random
import re
from pathlib import Path

import config

NAME_FILE = Path(__file__).resolve().parent / "my_name.txt"
TITLE_FILE = Path(__file__).resolve().parent / "my_title.txt"  # sir, ma'am, madam, miss or none

# How speech-to-text writes them, and how he says them.
TITLES = {"sir": "sir", "ma'am": "ma'am", "maam": "ma'am", "mam": "ma'am", "ma am": "ma'am", "mum": "ma'am", "marm": "ma'am",
          "madam": "madam", "madame": "madam", "miss": "miss"}
NO_TITLE = "none"
_ANY = r"(?:" + "|".join(sorted(TITLES, key=len, reverse=True)) + r")"

# "call me Bruce", "from now on call me Master Wayne", "please call me Boss"
CALL_ME = re.compile(r"^(?:please |could you |can you |from now on |just )*call me (?!(?:a|an|back|later|tomorrow|when|if|at|on|in|now|right now)\b)(.+?)(?: from now on| please| instead)*$")

# Words people put in front of or after their name when answering "what should I call you?"
_LEAD = re.compile(r"^(?:(?:you can|you could|please|just|i'd like you to|i would like you to|i want you to|"
                   r"call me|my name is|my name's|the name is|the name's|it's|it is|i'm|i am|name)\s+)+")
_TRAIL = re.compile(r"(?:\s+(?:please|thanks|thank you|thankyou|i guess|i think|instead|from now on|(?:right |for |from )?now))+$", re.I)


def load() -> str:
    """The saved name, or '' if Steward hasn't been told yet."""
    try:
        # "call me Batman now" used to be saved as "Batman Now", so those words are taken off here as well
        return _TRAIL.sub("", NAME_FILE.read_text(encoding="utf-8").strip())
    except OSError:
        return ""


def clean(answer: str) -> str:
    """Turn a spoken or typed answer into the name to use.
    "You can call me Bruce, please." -> "Bruce"; "Batman now" -> "Batman"; "master wayne" -> "Master Wayne"."""
    text = re.sub(r"[^\w\s'-]", " ", answer or "").lower()
    text = re.sub(r"\s+", " ", text).strip()
    text = _TRAIL.sub("", _LEAD.sub("", text)).strip(" '-")
    if text in config.STOP_PHRASES:
        return ""
    if not text or len(text) > 40 or len(text.split()) > 4:
        return ""  # nothing heard, or a whole sentence rather than a name
    if text in TITLES or text == "boss":
        return TITLES.get(text, text)  # titles read better in lower case mid-sentence ("Very good, sir.")
    return " ".join(w[:1].upper() + w[1:] for w in text.split())


def use(name: str, save: bool = True):
    """Start calling the user `name` (and remember it for next time)."""
    config.YOUR_TITLE = name
    if save:
        try:
            NAME_FILE.write_text(name + "\n", encoding="utf-8")
        except OSError as e:
            print(f"[name] Couldn't save your name ({e}). I'll ask again next time.")


# ---- Sir or ma'am ----

def title() -> str:
    """"sir", "ma'am", "madam", "miss", or "" if you only want your name."""
    if config.YOUR_TITLE.lower() in TITLES.values():
        return config.YOUR_TITLE.lower()  # you gave no name, only this
    try:
        saved = TITLE_FILE.read_text(encoding="utf-8").strip().lower()
    except (OSError, UnicodeError):
        return "sir"
    return "" if saved == NO_TITLE else TITLES.get(saved, "sir")


def use_title(new: str):
    """Say `new` where he'd say "sir". "" means only your name."""
    if new and config.YOUR_TITLE.lower() in TITLES.values():
        use(new)  # there's no name to go with it
    try:
        TITLE_FILE.write_text((new or NO_TITLE) + "\n", encoding="utf-8")
    except OSError as e:
        print(f"[name] Couldn't save that ({e}). I'll have forgotten it next time.")


def ways() -> list:
    """What he can call you: your name, your title, or both."""
    return list(dict.fromkeys(way for way in (config.YOUR_TITLE, title()) if way))


_said = []  # what he called you the last two times


def mix(text: str) -> str:
    """Steward's sentences are written with ", sir". Put your name or your title there: sometimes the one,
    sometimes the other, and never the same one three times in a row. A "ma'am" is replaced too: the AI may
    still use the old one after you switched to "sir", and you're never called both. Words in quotes stay as they are."""
    options = ways()

    def pick(m):
        if text.find('"') < m.start() < text.rfind('"') and '"' in text:
            return m[0]  # it may be a message he's about to send, and that must be shown exactly
        fresh = [way for way in options if _said[-2:] != [way, way]] or options
        _said.append(random.choice(fresh))
        del _said[:-2]
        return ", " + _said[-1]
    return re.sub(r", (?:sir|ma['\u2019]am|madam|miss)(?=[.,?!:;]|$)", pick, text)


_FILLER = re.compile(r"(?:please|now|thanks|thank you|ok|okay|hey|hi|from now on|instead|actually|then| )*")
_SWAP = re.compile(rf"(?:change|switch|swap|replace|turn) (?:the |from |that |your |my )*(?:word |title )?{_ANY} (?:to|for|into|with|by) (?:a |the )?(?P<title>{_ANY})")
_MY_TITLE = re.compile(rf"(?:(?:change|switch|set) my title to|use|say(?= \S+ (?:not|instead of|rather than) )) (?P<title>{_ANY})(?: (?:and )?(?:not|instead of|rather than) {_ANY})?")
_CALL_TITLE = re.compile(rf"(?:call|address) me (?:as )?(?:a )?(?P<title>{_ANY})(?: (?:and )?(?:not|instead of|rather than) {_ANY})?")
_NO_TITLE = re.compile(rf"(?:(?:don't|dont|do not|never|stop) (?:call|calling|say|saying|use|using) (?:me )?{_ANY}(?: to me| any ?more)?"
                       r"|(?:only |just )*call me (?:only |just )*by my name)")
_NEW_NAME = re.compile(r"(?:change|switch|set) my name (?:to|into) (.+)")
_ASKED = re.compile(r"^(?:(?:please|can you|could you|would you|will you|i want you to|i'd like you to|and|but|also|then|just|from now on|now|hey|okay|ok) )+")


def understand(cmd: str):
    """What you want to be called: (name, title), each None if you didn't say. Title "" is "only my name".
    "Change sir to ma'am and call me Sarah" gives ("Sarah", "ma'am"). None if it's about something else."""
    plain = re.sub(r"\b(dr|mrs?|ms|prof|st)\.", r"\1", cmd.lower().replace("\u2019", "'"))
    parts = [re.sub(r"\s+", " ", re.sub(r"[^\w\s'-]", " ", part)).strip()
             for part in re.split(r"[,.;!?]+(?:\s|$)|\b(?:and|or|but)\b", plain)]
    name = new_title = None
    for part in parts:
        part = _TRAIL.sub("", _ASKED.sub("", part + " ").strip())
        if _FILLER.fullmatch(part):
            continue
        if m := _SWAP.fullmatch(part) or _MY_TITLE.fullmatch(part) or _CALL_TITLE.fullmatch(part):
            new_title = TITLES[m["title"]]
        elif _NO_TITLE.fullmatch(part):
            new_title = new_title or ""
        elif (m := _NEW_NAME.fullmatch(part) or CALL_ME.match(part)) and clean(m[1]):
            name = clean(m[1])
        elif part in TITLES and (name or new_title is not None):  # "call me Sarah or ma'am"
            new_title = TITLES[part]
        elif re.fullmatch(r"[\w'-]+", part) and new_title and name is None:  # "call me ma'am or Sarah"
            name = clean(part)
        else:
            return None
    if name and name in TITLES.values():
        name, new_title = None, name
    return None if name is None and new_title is None else (name, new_title)


def change(name, new_title) -> str:
    """Do what understand() found. Returns what to say."""
    first_time = not TITLE_FILE.exists()
    if name:
        before = title()
        use(name)
        if new_title is None and before != title():
            use_title(before)  # until now there was only the title: keep it next to the name
    has_name = config.YOUR_TITLE.lower() not in TITLES.values()
    if new_title:
        use_title(new_title)
        return f"Very good, {new_title}." + (f" You are {name} now." if name else "")
    if new_title == "":
        if not has_name:
            return "Certainly. What is your name, then? Say: call me, and then your name."
        use_title("")
        return f"Very good. Just {config.YOUR_TITLE}, then."
    if first_time and title() == "sir":
        use_title("sir")  # so he mentions it only once
        return f"Very good. You are {name} now. If I should say ma'am instead of sir, just tell me."
    return f"Very good. You are {name} now."


def title_from(answer: str) -> str:
    """The answer to "sir, ma'am or just your name?". Anything else than a title is just the name."""
    plain = re.sub(r"[^\w\s']", " ", answer.lower().replace("\u2019", "'"))
    found = re.findall(rf"(?<!not )(?<!never )\b({_ANY})\b", plain)
    return TITLES[found[-1]] if found else ""


def ask_first_time(mouth, ears, listen=lambda ears, seconds: ears.listen(timeout=seconds), introduced=False):
    """On the very first start, ask what to call the user. Later starts just load the saved name.
    `introduced` is True when he has just said who he is (see his_name.py)."""
    saved = load()
    if saved:
        config.YOUR_TITLE = saved
        return
    import his_name  # here, because his_name.py uses this file too
    print(f"[name] First start: {his_name.current} would like to know what to call you (say it, or type it and press Enter).")
    mouth.say("And what would you like me to call you?" if introduced else
              f"Good evening. I'm {his_name.current}, your butler. Before we begin, what would you like me to call you?")
    for attempt in range(2):
        name = clean(listen(ears, 15))
        if name:
            use(name)
            if name not in TITLES.values():
                TITLE_FILE.unlink(missing_ok=True)
                mouth.say(f"Very good, {name}. Shall I also call you sir or ma'am, or just {name}?")
                use_title(title_from(listen(ears, 15)))
            print(f"[name] Saved. {his_name.current} will call you \"{name}\". Say \"call me ...\" to change it.")
            mouth.say(f"Very good, {title() or name}. I shall remember that.")
            return
        if attempt == 0:
            mouth.say("I'm sorry, I didn't catch that. Just your name, or whatever you'd like me to call you.")
    use("sir", save=False)  # ask again next time
    mouth.say("No matter. I'll call you sir for now, and you can tell me later by saying: call me, and then your name.")
