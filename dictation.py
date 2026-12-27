"""
Tidies what you dictate, such as "write down that, um, I'll be late".

Most of the work is done by the AI, which is told (in brain.py) to leave out filler words and false starts and to
write proper sentences and paragraphs. This file is the safety net for the words that never mean anything, "um",
"uh", "erm" and "hmm", because the free AIs sometimes leave one in. "Like" and "you know" can be real
words, so only the AI decides about those.

It only touches things you said out loud. What you typed or pasted is left exactly as it is.
"""
import re

_spoken = ""  # the command being carried out, if it was said out loud

# "Word for word" or "keep the ums": you want every sound written down.
_KEEP_ALL = re.compile(r"\b(?:word for word|verbatim|(?:keep|leave|include|with)\b(?: in)?(?: all)?(?: of)?(?: the| my)? "
                       r"(?:um+s?|uh+s?|fillers?|filler words))\b", re.I)

_UM = r"(?:um+|uh+m*|erm+|hmm+)"
# Not part of something else: "uh-huh", "um@site.com", "5 um" (a tiny length).
_ALONE = rf"(?<![\w@./'’-])(?<!\d ){_UM}(?![\w@/'’\-]|\.\w)"
_RUN = rf"{_ALONE}(?:[,\s]+{_ALONE})*"
# At the start of a sentence it takes its comma or dots along, and the next word gets the capital.
_FIRST = re.compile(rf"(^\s*|[.!?][\"”)]?\s+|\n\s*|[\"“(])(?i:{_RUN})(?![\"”])[,.!?…]*[^\S\n]*(\w?)")
_LAST = re.compile(rf",?[^\S\n]+{_RUN}(?=[.!?…\n]|\s*$)")
_MIDDLE = re.compile(rf"(,?)[^\S\n]+{_RUN},?(?=\s)")
# After these words a comma around "um" was only the pause: "I'll, uh, be late". After others it may be needed: "eggs, um, milk".
_NO_COMMA = re.compile(r"(?:^|[^\w'’])(?:i|you|we|they|he|she|it|(?:\w+['’](?:ll|m|re|ve|d))|a|an|the|my|your|our|this|to|of|for|from|in|on|at|with|by|"
                       r"and|or|but|that|is|are|was|were|be|will|would|can|could|should|have|has|had|do|did|just|went|go)$", re.I)


def start_command(cmd: str, spoken: bool):
    """A new command from the user. steward.py calls this."""
    global _spoken
    _spoken = cmd if spoken else ""


def tidy(text: str) -> str:
    """The text without "um" and "uh", if the user dictated it."""
    if not _spoken or _KEEP_ALL.search(_spoken):
        return text
    new = _FIRST.sub(lambda m: m[1] + m[2].upper(), text)
    new = _MIDDLE.sub(lambda m: "" if _NO_COMMA.search(m.string, 0, m.start()) else m[1], _LAST.sub("", new))
    return new if new.strip() else text  # "um" was all there was, so it was meant


# ---- Google Docs ----
_ITEM = re.compile(r"\s*(?:[-*•]|\d{1,2}[.)])\s+(?=\S)")


def lines_for_docs(text: str) -> list:
    """The lines to type in Google Docs. Docs turns "- milk" into a list by itself and starts the next line with a bullet
    or number, so only a list's first line keeps its own. An empty line ends a list."""
    lines, in_list = [], False
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        item = _ITEM.match(line)
        if item and in_list:
            line = line[item.end():]
        elif in_list and line.strip():
            lines.append("")
        in_list = bool(item)
        lines.append(line)
    return lines
