"""
Reading files: PDFs and text files of any length, for the AI to look things up in or for Steward to read out loud.

Reading out loud doesn't go through the AI. The words go straight from the file to the voice, a few sentences
at a time, so a whole book costs nothing extra and he can stop anywhere and carry on from there later.

How it fits together: the read_file_aloud tool (tools.py) calls choose(). When the command is dealt with,
steward.py sees that something is waiting and calls read_out().
"""
import re
import time
from pathlib import Path

TEXT_TYPES = {".txt", ".md", ".csv", ".log", ".json", ".ini", ".py", ".html", ".htm", ".rtf", ".srt"}
READABLE = {".pdf", ".txt", ".md", ".csv", ".log"}  # what to look for when only a name was given
MAX_TEXT_BYTES = 20_000_000
PAGE_LETTERS = 3000   # a text file has no pages, so it's cut into pages of about this many letters
PIECE_LETTERS = 400   # how much is spoken in one go
PAUSE_EVERY = 60      # seconds of reading before he pauses to hear if you want him to stop
PAUSE_SECONDS = 2.5


class Problem(Exception):
    """Why a file can't be read, in words for the user."""


class Document:
    def __init__(self, path: Path, pages: list, is_pdf: bool):
        self.path, self.pages, self.is_pdf = path, pages, is_pdf
        self.pieces = None  # [(page number, text, does a paragraph end here)], made when it's read out loud
        self.at = 0         # the piece to read next


current = None      # the document he read from last, so "carry on reading" works
waiting = False     # True when current should be read out as soon as the command is dealt with
stopped_at = 0.0    # when he stopped half-way


# ------------------------------------------------------------------ getting the words ---

def load(path: Path) -> Document:
    if path.suffix.lower() in (".docx", ".doc", ".odt"):
        raise Problem(f"{path.name} is a Word document. Open it with open_file first, then use work_in_word.")
    with open(path, "rb") as f:
        start = f.read(1024)
    if b"%PDF-" in start:
        return Document(path, _pdf_pages(path), True)
    if path.suffix.lower() == ".pdf":
        raise Problem(f"{path.name} isn't a proper PDF. It may be damaged or only half downloaded.")
    if path.stat().st_size > MAX_TEXT_BYTES:
        raise Problem(f"{path.name} is far too big to be something to read.")
    text = _decode(path.read_bytes())
    if "\0" in text and path.suffix.lower() not in TEXT_TYPES:
        raise Problem(f"{path.name} isn't a text file or a PDF, so there are no words in it I can read.")
    if not text.strip():
        raise Problem(f"{path.name} is empty.")
    return Document(path, _cut(text, PAGE_LETTERS), False)


def _decode(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):  # older Notepad's "Unicode"
        return data.decode("utf-16", errors="replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")  # older Windows programs


def _pdf_pages(path: Path) -> list:
    try:
        import pypdfium2
    except ImportError:
        raise Problem("The part that reads PDFs isn't installed yet. Close Steward and start him again to install it.")
    try:
        pdf = pypdfium2.PdfDocument(path)
    except pypdfium2.PdfiumError as e:
        if "password" in str(e).lower():
            raise Problem(f"{path.name} is locked with a password, so I can't read it.")
        raise Problem(f"I couldn't open {path.name}. It may be damaged or only half downloaded.")
    try:
        pages = []
        for page in pdf:
            words = page.get_textpage()
            pages.append(words.get_text_range().replace("\r\n", "\n").replace("\r", "\n"))
            words.close()
            page.close()
    finally:
        pdf.close()
    if not any(re.search(r"\w", p) for p in pages):
        raise Problem(f"{path.name} has no words in it, only pictures of the pages (a scan), so it can't be read out. "
                      "If the user opens it on the screen, look_at_screen can read the page that's showing.")
    return pages


def _cut(text: str, size: int) -> list:
    """Cut text into parts of about `size` letters: after a paragraph if possible, else a line, a sentence or a word."""
    parts, text = [], text.strip()
    while len(text) > size:
        end = 0
        for between in (r"\n\s*\n", r"\n", r"(?<=[.!?])[\"')\]\u201d\u2019]*\s", r"(?<=[,;:])\s", r"\s"):
            ends = [m.end() for m in re.finditer(between, text[:size])]
            if ends and ends[-1] > size // 3:
                end = ends[-1]
                break
        end = end or size
        parts.append(text[:end].strip())
        text = text[end:].strip()
    return parts + [text] if text else parts


def for_ai(doc: Document, page: int = 1, limit: int = 8000) -> str:
    """Pages from `page` on, as much as the free AIs can take in one go."""
    total = len(doc.pages)
    if not 1 <= page <= total:
        return f"{doc.path.name} has only {total} page{'s' if total > 1 else ''}."
    text = doc.pages[page - 1][:limit * 3 // 2]  # a very full page may be a bit longer
    cut = len(text) < len(doc.pages[page - 1])
    last = page
    while last < total and len(text) + len(doc.pages[last]) <= limit:
        text += "\n\n" + doc.pages[last]
        last += 1
    if total == 1 and not cut:
        return text
    return (f"[{doc.path.name}, page {page}{f' to {last}' if last > page else ''} of {total}.{' This page was cut short.' if cut else ''}"
            f"{f' For more, call again with page {last + 1}.' if last < total else ''}]\n{text}")


# ------------------------------------------------------------ making it nice to hear ---

_PAGE_NUMBER = re.compile(r"\W*(?:page\s*)?\d+(?:\s*(?:/|of)\s*\d+)?\W*", re.I)
_BULLET = re.compile(r"^\s*(?:[\u2022\u25cf\u25cb\u25aa\u25a0\u2023\u2043\uf0b7\u00b7]|[-*\u2013](?=\s))\s*")
_ENDS = re.compile(r"[.!?:;,\u2026][\"')\]\u201d\u2019]*$")


def _without_headers(pages: list) -> list:
    """Drop page numbers, and the title or name printed at the top or bottom of every page. Lists of lines."""
    pages = [[line.strip() for line in p.split("\n")] for p in pages]

    def edges(lines):
        full = [i for i, line in enumerate(lines) if line]
        return set(full[:2] + full[-2:])

    def alike(line):
        return re.sub(r"\d+", "#", line.lower())

    seen = {}
    for lines in pages:
        for line in {alike(lines[i]) for i in edges(lines)}:
            seen[line] = seen.get(line, 0) + 1
    often = {line for line, times in seen.items() if times >= 3 and times > len(pages) * 0.4}
    return [[line for i, line in enumerate(lines)
             if i not in edges(lines) or not (alike(line) in often or _PAGE_NUMBER.fullmatch(line))] for lines in pages]


def _paragraphs(lines: list, wrapped=True) -> list:
    """Join the lines of a page into paragraphs, with a pause (a full stop) after headings and list items.
    wrapped: a line ends where the paper does, not where the paragraph does."""
    longest = max(map(len, lines), default=0)
    if not wrapped:
        lines = [part for line in lines for part in (line, "")]
    paragraphs, so_far = [], ""
    for i, line in enumerate(lines + [""]):
        bullet = _BULLET.match(line)
        if (not line or bullet) and so_far:
            paragraphs.append(so_far)
            so_far = ""
        line = line[bullet.end():] if bullet else line
        if not line:
            continue
        if re.search(r"\w[\u00ad\ufffe\x02]$", so_far):  # a word broken over two lines
            so_far = so_far[:-1] + line
        elif re.search(r"[a-z]-$", so_far) and line[0].islower():
            so_far = so_far[:-1] + line
        else:
            so_far = f"{so_far} {line}".strip()
        following = lines[i + 1] if i + 1 < len(lines) else ""
        if len(line) < longest * 0.6 and following[:1].isupper() and not _ENDS.search(line):
            paragraphs.append(so_far)  # a short line, then a new start: a heading
            so_far = ""
    return paragraphs


def _speakable(text: str) -> str:
    text = re.sub(r"!?\[([^\]]+)\]\([^)\s]+\)", r"\1", text)          # [a link](https://...) in .md files
    text = re.sub(r"(?:https?://|www\.)\S+?(?=[.,;:!?)\]]*(?:\s|$))", "a web link", text)
    text = re.sub(r"^#{1,6}\s+|[*_`~]{2,}|`|(?<!\w)[*_](?=\w)|(?<=\w)[*_](?!\w)", "", text)
    text = re.sub(r"[\u00ad\ufffe\x00-\x08\x0b-\x1f]", "", text)
    text = re.sub(r"(?:\s?[._]){4,}|-{3,}|={3,}", ", ", text)         # the dots in a table of contents
    text = re.sub(r"\s+", " ", text).strip(" ,")
    if not re.search(r"\w", text):
        return ""
    return text if _ENDS.search(text) else text + "."


def make_pieces(doc: Document) -> list:
    pages = [p.split("\n") for p in doc.pages]
    if doc.is_pdf:
        by_page = [_paragraphs(lines) for lines in _without_headers(doc.pages)]
    elif doc.path.suffix.lower() == ".csv":
        by_page = [[", ".join(cell.strip(' "') for cell in line.split(",") if cell.strip(' "')) for line in lines] for lines in pages]
    else:
        # Most text files have a whole paragraph (or one thing on a list) per line. Older ones are cut off at about 80 letters.
        wrapped = 60 < max(len(line.strip()) for lines in pages for line in lines) < 120
        by_page = [_paragraphs([line.strip() for line in lines], wrapped) for lines in pages]
    # A sentence that runs on over the page break is read in one go, on the page where it ends.
    for before, after in zip(by_page, by_page[1:]):
        if before and after and after[0][:1].islower() and not re.search(r"[.!?][\"')\]\u201d\u2019]*$", before[-1]):
            starts = [m.end() for m in re.finditer(r"[.!?][\"')\]\u201d\u2019]*\s+", before[-1])]
            tail = before[-1][starts[-1] if starts else 0:]
            if len(tail) > PIECE_LETTERS:
                continue
            before[-1] = before[-1][:len(before[-1]) - len(tail)].strip()
            joined = tail.rstrip("-\u00ad\ufffe\x02")
            after[0] = joined + ("" if joined != tail else " ") + after[0]
    pieces = []
    for number, paragraphs in enumerate(by_page, 1):
        for paragraph in map(_speakable, paragraphs):
            parts = _cut(paragraph, PIECE_LETTERS)
            for i, part in enumerate(parts, 1):
                last = pieces[-1] if pieces else None
                if last and last[0] == number and last[2] and i == len(parts) == 1 and len(last[1]) + len(part) < PIECE_LETTERS // 2:
                    pieces[-1] = (number, f"{last[1]} {part}", True)  # short lines together, or he'd sound chopped up
                else:
                    pieces.append((number, part, i == len(parts)))
    return pieces


# ------------------------------------------------------------------- reading out loud ---

def choose(doc: Document = None, page: int = None) -> str:
    """Get a document ready to be read out. Without one: the last one, from where he stopped."""
    global current, waiting
    if doc is None:
        doc = current
        if doc is None:
            raise Problem("Nothing has been read yet. Ask the user which file to read.")
    if doc.pieces is None:
        doc.pieces = make_pieces(doc)
    if not doc.pieces:
        raise Problem(f"There's nothing in {doc.path.name} that can be read out loud.")
    if page is not None:
        if not 1 <= page <= len(doc.pages):
            raise Problem(f"{doc.path.name} has only {len(doc.pages)} page{'s' if len(doc.pages) > 1 else ''}.")
        # The first page from there on with words on it.
        doc.at = next((i for i, piece in enumerate(doc.pieces) if piece[0] >= page), len(doc.pieces) - 1)
    elif doc.at >= len(doc.pieces):
        doc.at = 0  # it was finished, so start again
    current, waiting = doc, True
    return f"Ready. {doc.path.name} will be read out loud right after your reply. Don't read or repeat any of it yourself."


def unfinished() -> bool:
    return bool(stopped_at) and current is not None and current.at < len(current.pieces)


_POLITE = r"(?:(?:please|ok|okay|now|can you|could you|yes) )*"
_CARRY_ON = re.compile(rf"{_POLITE}(?:carry on|continue|keep going|keep on|keep(?= reading)|go on|resume)(?P<what> with)?"
                       r"(?P<reading> (?:reading|to read)| (?:the |that |my )?(?:reading|file|pdf|book|document|story))?"
                       r"(?: (?:it|that|the file|the pdf|the document|to me|aloud|out loud|from there|where you (?:left off|stopped|were)))*"
                       r"(?: please| sir)*")


def understand(cmd: str) -> bool:
    """Is this "carry on reading"? A bare "continue" only counts just after he stopped: it could be about anything."""
    if not unfinished():
        return False
    text = re.sub(r"\s+", " ", re.sub(r"[^\w\s']", " ", cmd.lower())).strip()
    m = _CARRY_ON.fullmatch(text)
    return bool(m) and (bool(m["reading"]) or time.time() - stopped_at < 120)


def intro(can_listen: bool) -> str:
    doc = current
    page, pages = doc.pieces[doc.at][0], len(doc.pages)
    where = "" if pages == 1 else f"from page {page} of {pages}" if doc.at else f"all {pages} pages"
    how = "Press Escape to end it, or say stop when I pause." if can_listen else "Press Escape to end it."
    return f"Reading {doc.path.stem}{', ' + where if where else ''}, sir. {how}"


def where_stopped() -> str:
    page = f" on page {current.pieces[current.at][0]}" if len(current.pages) > 1 else ""
    return f'I\'ve stopped{page}, sir. Say "carry on reading" when you want the rest.'


def read_out(mouth, pause=None):
    """Read the waiting document until its end or until something stops it. pause(seconds) listens for a moment
    and returns something true if he should stop. Returns that, or None."""
    global waiting, stopped_at
    waiting = False
    doc, answer, last_pause = current, None, time.time()

    def go_on(i) -> bool:
        nonlocal answer, last_pause
        doc.at = first + i + 1
        since = time.time() - last_pause
        if pause is None or doc.at >= len(doc.pieces) or since < PAUSE_EVERY or (since < PAUSE_EVERY * 2 and not doc.pieces[doc.at - 1][2]):
            return True
        answer = pause(PAUSE_SECONDS)
        last_pause = time.time()
        return not answer

    first = doc.at
    print(f"  [reader] {doc.path.name}, from page {doc.pieces[first][0]}")
    mouth.read_out([text for _, text, _ in doc.pieces[first:]], go_on)
    stopped_at = time.time()
    return answer
