"""
What you call Steward.

The first time Steward starts, he says you can call him Steward or pick another name, and saves
your answer in his_name.txt (next to this file). The new name is also the word that gets his attention.
Change it any time by saying "Steward, change your name to Jarvis", or "change your name back to Steward".
"""
import difflib
import re
from pathlib import Path

import config
import my_name

NAME_FILE = Path(__file__).resolve().parent / "his_name.txt"
DEFAULT = "Steward"
current = DEFAULT  # the name in use now

# "Hey Jarvis" is just calling him: these can come before his name.
GREETINGS = {"", "hey", "hi", "hello", "ok", "okay", "yo", "oh", "um", "uh", "so"}

_NOW = r"(?:\s+(?:from now on|now|instead|please))*"
# "change your name to Jarvis", "rename yourself Jarvis", "from now on your name is Jarvis"
_CHANGE_TO = re.compile(
    r"^(?:please |can you |could you |can i |i want to |i'd like to |i would like to |let's |from now on |now )*"
    r"(?:(?:change|set|switch) your name(?: from \w+)?(?: back)? to|rename (?:yourself|you)(?: to| as)?|"
    r"call yourself|name you|your (?:new )?name is(?: now)?(?! what)|"
    r"(?:i'll |i will |i'm going to |let me )?call you(?! (?:back|later|tomorrow|tonight|when|if|at|on|in|a|an|the|that|this|out|by)\b))"
    r"\s+(.+?)" + _NOW + "$")
# "change your name", "can I give you a new name": he has to ask which one
_CHANGE = re.compile(
    r"^(?:please |can you |could you |can i |i want to |i'd like to |i would like to |let's |yes |no |okay )*"
    r"(?:(?:change|switch)(?: (?:your name|it|that))?|rename you(?:rself)?|"
    r"(?:give|pick|choose|use) (?:you )?(?:a |an )?(?:different|new|another|other) (?:name|one)|"
    r"(?:a )?(?:different|new|another) (?:name|one)|something else|not steward)" + _NOW + "$")

# Answers to "what would you like to call me?" that mean "Steward is fine".
_KEEP = re.compile(
    r"^(?:(?:no|nope|nah|yes|yeah|yep|sure|okay|ok|fine|good|great|perfect|thanks|thank you|please|sir|"
    r"keep (?:it|that|your name)|leave it|don't change(?: it| your name)?|it's fine|that's (?:fine|good|okay|ok|great|perfect)|"
    r"as it is|the same|i like (?:it|that)|that works|i don't (?:mind|care)|i don't know|not sure|whatever|you choose|skip|stop|cancel|never ?mind)\s*)+$")
_LEAD = re.compile(
    r"^(?:(?:yes|yeah|no|okay|ok|well|um|uh|please|just|maybe|how about|what about|let's go with|let's use|let's say|go with|"
    r"i think|i'll call you|i will call you|i want to call you|i'd like to call you|i would like to call you|"
    r"i'm going to call you|can i call you|call you|you are|you're|your name is|your name should be|it's|it is|"
    r"(?:change|switch|set|make) (?:it|that|your name)(?: to)?|name you|the name)\s+)+")

# "Jarvis sounds good" -> "Jarvis"
_TAIL = re.compile(r"\s+(?:is|sounds|works|would be|will be|will do|it is)(?: (?:just|very|really))?(?: (?:fine|good|great|okay|ok|nice|perfect|for me))*$")

# Names that would get in the way of commands: "Stop" as a name would break saying stop.
_COMMAND_WORDS = set("""stop cancel yes yeah no not never okay ok hey hi hello please sir open close launch play pause search
    find look show tell read write type press click delete send buy what who when where why how is are can could will the
    a an it you me my i this that and or google chrome youtube goodbye change rename name names shutdown shut down mute volume computer's""".split())
# These turn up at the end of ordinary sentences ("what am I doing on Friday"), so there he needs the comma.
_CALENDAR = set("""monday tuesday wednesday thursday friday saturday sunday january february march april may june july
    august september october november december today tomorrow tonight""".split())
# "Search for Jarvis" is about the name, not calling him.
_ABOUT_IT = re.compile(r"\b(?:for|to|on|in|at|about|of|the|a|an|by|with|from|is|are|called|named|open|launch|play|search|google|call|"
                       r"and|or|email|message|text|tell|ask|my|this|next|last)$", re.I)


def _plain(text: str) -> str:
    text = re.sub(r"\b(\w)\.(?=\w\b)", r"\1", (text or "").replace("\u2019", "'"))  # "J.A.R.V.I.S." -> "JARVIS"
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s'-]", " ", text)).strip().lower()


def clean(answer: str) -> str:
    """Turn an answer into a name for him, or '' if it can't be one.
    "I'll call you Jarvis, please." -> "Jarvis"."""
    text = my_name._TRAIL.sub("", _TAIL.sub("", my_name._TRAIL.sub("", _LEAD.sub("", _plain(answer))))).strip(" '-")
    words = text.split()
    if not 2 <= len(text) <= 30 or len(words) > 3 or not re.search(r"[^\W\d_]", text):
        return ""
    if text in config.STOP_PHRASES or words[0] in _COMMAND_WORDS or words[-1] in _COMMAND_WORDS:
        return ""
    if text in config.WAKE_WORDS:
        return DEFAULT  # "Stewart" is just how it was heard
    return " ".join(w[:1].upper() + w[1:] for w in words)


def wanted(cmd: str):
    """Is this a request to change his name? The new name, '' if he has to ask which, None if it isn't one."""
    text = _plain(cmd)
    if _CHANGE.match(text) and "name" in text or re.match(r"^(?:please )?rename you", text) and _CHANGE.match(text):
        return ""
    m = _CHANGE_TO.match(text)
    return clean(m.group(1)) if m else None


def is_clear_request(cmd: str) -> bool:
    """Only about his name, so he can react even when he wasn't called ("your name is Bob" may be the TV)."""
    return wanted(cmd) is not None and bool(re.search(r"\b(?:change|switch|set) your name\b|\brename you", _plain(cmd)))


def load() -> str:
    """The saved name, or '' if it was never chosen."""
    try:
        return clean(NAME_FILE.read_text(encoding="utf-8"))
    except (OSError, UnicodeError):
        return ""


def use(name: str):
    """Answer to `name` from now on, and remember it for next time."""
    global current
    current = name
    try:
        NAME_FILE.write_text(name + "\n", encoding="utf-8")
    except OSError as e:
        print(f"[name] Couldn't save my name ({e}). I'll be {DEFAULT} again next time.")


# ---- Hearing the name ----

def _pattern() -> str:
    return r"[\s.,-]+".join(re.escape(w) for w in re.split(r"[\s-]+", current)) + r"(?:['\u2019]s)?(?![\w/@]|[-.]\w)"


def find(heard: str):
    """Where the chosen name is used to call him, as a regex match with the group "name". Else None.
    He's called at the start of a sentence or at the very end, so a name that's also an ordinary
    word, like Friday, doesn't get cut out of the middle of a question."""
    if current == DEFAULT:
        return None  # steward.py looks for "Steward" itself
    hello = "(?:(?:" + "|".join(w for w in GREETINGS if w) + r")\b\W*)*"
    m = re.search(rf"(?:^\W*|[.!?]\s+){hello}(?P<name>{_pattern()})", heard, re.I)
    if m:
        return m
    m = re.search(rf"(?<![\w/.@-])(?P<name>{_pattern()})\W*$", heard, re.I)
    if m:
        before = heard[:m.start()].rstrip()
        if before.endswith((",", ";", ":", "-")) or (current.lower() not in _CALENDAR and not _ABOUT_IT.search(before)):
            return m
    return None


def sounds_like(word: str) -> bool:
    """A near miss, like "Jervis" for Jarvis. Short names must be heard exactly."""
    name = current.lower()
    return (name != DEFAULT.lower() and word.isalpha() and word != name and len(name) >= 5 and name not in _CALENDAR
            and word[:1] == name[:1] and abs(len(word) - len(name)) <= 1
            and difflib.SequenceMatcher(None, word, name).ratio() >= 0.83)


def strip_from_start(text: str) -> str:
    """"Jarvis, what's this?" -> "what's this?"."""
    return re.sub(rf"^{_pattern()}[\s,]*", "", text, flags=re.I)


# ---- Choosing the name ----

def choose(name: str, mouth, ears, confirm) -> bool:
    """Switch to `name`. A spoken name is checked first, because a misheard one is a nuisance to be stuck with."""
    if name != DEFAULT and not ears.last_typed and not confirm(f"{name}. Did I hear that right?"):
        return False
    use(name)
    print(f'[name] Saved. His name is "{name}". Say "change your name to ..." to change it.')
    return True


def ask(mouth, ears, listen, confirm) -> bool:
    """Listen for the answer to "what would you like to call me?". False if he got no usable answer."""
    for attempt in range(3):
        answer = listen(ears, 15)
        plain = re.sub(r"\bmy name\b", "your name", _plain(answer))  # repeating his own words: "change my name"
        if _KEEP.match(plain):
            use(current)
            return True
        if _CHANGE.match(plain):
            mouth.say("By all means. What shall my new name be?")
            continue
        name = wanted(plain) or clean(plain)
        if not name and any(re.search(rf"\b{re.escape(w)}\b", plain) for w in config.WAKE_WORDS):
            name = DEFAULT  # "Steward is fine"
        if name and choose(name, mouth, ears, confirm):
            return True
        if attempt < 2:
            if name:
                mouth.say("My mistake. Please say the name once more, or type it and press Enter.")
            elif plain:
                mouth.say("I'm afraid that won't do as a name. A short one, please, such as Jarvis or Winston.")
            else:
                mouth.say(f"I'm sorry, I didn't catch that. Say a name, or say {current} if you'd like to keep it.")
    return False


def ask_first_time(mouth, ears, listen, confirm) -> bool:
    """On the very first start, offer the choice. Later starts just load the saved name.
    Returns True if he introduced himself just now."""
    global current
    saved = load()
    if saved:
        current = saved
        return False
    if my_name.load():
        return False  # used before this question existed: not a new user
    print("[name] First start: keep the name Steward, or choose another (say it, or type it and press Enter).")
    mouth.say("Good evening. I'm Steward, your butler. You can call me Steward, or you can change my name. "
              "What would you like to call me?")
    if ask(mouth, ears, listen, confirm):
        mouth.say(f"Very good. {current} it is." if current != DEFAULT else "Very good. Steward it is.")
    else:
        mouth.say("No matter. I'll be Steward for now. To change it later, just say: change your name.")
    return True


def change(name: str, mouth, ears, listen, confirm):
    """The user asked for a new name. `name` is '' if they didn't say which."""
    if name:
        done = choose(name, mouth, ears, confirm)
        if not done:
            mouth.say("My mistake. What would you like to call me?")
    else:
        done = False
        mouth.say("Certainly. What would you like to call me?")
    if done or ask(mouth, ears, listen, confirm):
        mouth.say(f"Very good. From now on I am {current}.")
    else:
        mouth.say(f"No matter. I'm still {current}.")
