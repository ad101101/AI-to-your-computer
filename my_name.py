"""
What Steward calls you.

The first time Steward starts, he asks what you'd like to be called and saves your
answer in my_name.txt (next to this file). After that he just uses it.
Change it any time by saying "Steward, call me Bruce", or delete my_name.txt to be asked again.
"""
import re
from pathlib import Path

import config

NAME_FILE = Path(__file__).resolve().parent / "my_name.txt"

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
    if text in ("sir", "madam", "ma'am", "boss"):
        return text  # titles read better in lower case mid-sentence ("Very good, sir.")
    return " ".join(w[:1].upper() + w[1:] for w in text.split())


def use(name: str, save: bool = True):
    """Start calling the user `name` (and remember it for next time)."""
    config.YOUR_TITLE = name
    if save:
        try:
            NAME_FILE.write_text(name + "\n", encoding="utf-8")
        except OSError as e:
            print(f"[name] Couldn't save your name ({e}). I'll ask again next time.")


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
            print(f"[name] Saved. {his_name.current} will call you \"{name}\". Say \"call me ...\" to change it.")
            mouth.say(f"Very good, {name}. I shall remember that.")
            return
        if attempt == 0:
            mouth.say("I'm sorry, I didn't catch that. Just your name, or whatever you'd like me to call you.")
    use("sir", save=False)  # ask again next time
    mouth.say("No matter. I'll call you sir for now, and you can tell me later by saying: call me, and then your name.")
