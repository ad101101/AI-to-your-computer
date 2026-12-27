"""
Steward's window. This is what the start files and the shortcut open.

It does everything the black terminal window used to do: it gets updates, installs the parts on the
first start, asks for a key, and then runs steward.py in the background and shows the conversation.
It only uses parts that come with Python, so it can open before anything else is installed.

    python app.py             # open the window
    python app.py --launch    # open it on its own and return straight away (the start files use this)
    python app.py --key       # what Ctrl+Shift+G runs on Windows: also closes the window if it's in front
"""
import json
import math
import os
import platform
import queue
import re
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
import zlib
from pathlib import Path

import chat_history
import config

HERE = Path(__file__).resolve().parent
WINDOWS, MAC = os.name == "nt", platform.system() == "Darwin"
VENV_PYTHON = HERE / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")
INSTALLED = HERE / ".venv" / "steward-installed.txt"
GROQ_SKIPPED = HERE / "groq_skip.txt"
ICON_PLACE = HERE / "icon_place.txt"  # where you dragged the little icon to
PORT = 47823  # so a second double-click shows the window that's already open
MARK = "\x1e"  # see window_link.py
LONGEST = 20_000  # letters in one message: about eight pages. More costs a lot, or doesn't fit the free AIs

# The website's colours.
BG, PANEL, DEEP, LINE = "#2a0b11", "#3f151e", "#1c070b", "#5c2a34"
INK, SOFT, SILVER, CREAM, RED = "#f6eee2", "#d9cbbd", "#c9d0d6", "#fff1d6", "#b3303f"

BRAINS = {
    "groq": {
        "title": "Groq", "about": "Free with an account. The fastest.", "file": "groq_key.txt", "env": "GROQ_API_KEY",
        "page": "https://console.groq.com/keys",
        "steps": '1. Open the Groq page and sign in. "Continue with Google" is the easiest.\n'
                 '2. Click "Create API Key", type any name, and click Submit.\n'
                 "3. Copy the key and paste it here."},
    "gemini": {
        "title": "Google Gemini", "about": "Free, with daily limits.", "file": "gemini_key.txt", "env": "GEMINI_API_KEY",
        "page": "https://aistudio.google.com/apikey",
        "steps": "1. Open the Google page and sign in.\n"
                 '2. Click "Create API key" and copy it.\n'
                 "3. Paste it here. Google may use your requests to improve its products."},
    "claude": {
        "title": "Claude", "about": "Paid, about 1 to 2 cents a command. The smartest.", "file": "api_key.txt",
        "env": "ANTHROPIC_API_KEY", "page": "https://console.anthropic.com/settings/keys",
        "steps": "1. Open the Claude page and sign in.\n"
                 '2. Click "Create Key" and copy it.\n'
                 '3. Paste it here. (Signed in with "ant auth login"? Then just press Save.)'},
}


# ================================================================ KEYS ===

def saved_key(brain: str) -> str:
    try:
        return (HERE / BRAINS[brain]["file"]).read_text(encoding="utf-8-sig", errors="ignore").strip()
    except OSError:
        return ""


def has_key(brain: str) -> bool:
    return bool(saved_key(brain) or os.environ.get(BRAINS[brain]["env"], "").strip())


def save_key(brain: str, key: str):
    path = HERE / BRAINS[brain]["file"]
    path.touch(mode=0o600)  # only you can read it (Mac and Linux)
    path.write_text(key + "\n", encoding="utf-8")


# ============================================== RUNNING STEWARD (no drawing here) ===

class Behind(threading.Thread):
    """Everything that happens behind the window: updating, installing, and running Steward.
    It reports by putting (kind, details) on `events`, which the window reads."""

    def __init__(self, events):
        super().__init__(daemon=True)
        self.events, self.proc, self.closing = events, None, False
        self.key_ready = threading.Event()
        self.lock = threading.Lock()

    def tell(self, kind, **data):
        self.events.put((kind, data))

    def start_program(self, args, **more):
        env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
        for info_name, info in BRAINS.items():
            if saved_key(info_name):
                env[info["env"]] = saved_key(info_name)
        with self.lock:
            if self.closing:
                raise SystemExit
            self.proc = subprocess.Popen([str(a) for a in args], cwd=HERE, env=env, stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
                                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), **more)
        return self.proc

    def do(self, *args, each_line=lambda line: None) -> int:
        """Run something to the end and put what it prints in the log."""
        proc = self.start_program(args, stdin=subprocess.DEVNULL, start_new_session=not WINDOWS)  # see stop()
        for line in proc.stdout:
            if line.strip():
                self.tell("log", text=line.rstrip())
                each_line(line.strip())
        return proc.wait()

    def run(self):
        try:
            self.set_up()
            self.run_steward()
        except SystemExit:
            pass
        except Exception as e:
            self.tell("log", text=traceback.format_exc())
            self.tell("failed", text=f"Something went wrong while starting ({e}).")

    def set_up(self):
        python = Path(sys.executable)
        if WINDOWS and python.name.lower() == "pythonw.exe":
            python = python.with_name("python.exe")

        self.tell("step", text="Checking for updates")
        def update_line(line):
            if "Downloading" in line or "Installing" in line:
                self.tell("step", text="Updating to the newest version")
        if self.do(python, "update.py", each_line=update_line) == 3:
            self.tell("restart")  # this window itself was updated
            raise SystemExit

        self.tell("step", text="Getting ready")
        works = False
        if VENV_PYTHON.exists():
            try:
                works = self.do(VENV_PYTHON, "-c", "pass") == 0
            except OSError:
                pass  # the Python it was made with is gone
        if not works:
            self.tell("first_time")
            self.tell("step", text="Making a place for my parts")
            INSTALLED.unlink(missing_ok=True)
            if self.do(python, "-m", "venv", "--clear", ".venv") != 0:
                raise RuntimeError("Python couldn't make the .venv folder")
        if not INSTALLED.exists():
            self.tell("step", text="Downloading the parts I need")
            if self.do(VENV_PYTHON, "install_deps.py", each_line=self.install_line()) != 0:
                raise RuntimeError("some parts couldn't be installed. Is the internet working?")
            INSTALLED.write_text("done\n")
        self.tell("step", text="Nearly there")
        self.do(VENV_PYTHON, "make_shortcut.py", "--first-run")

        if not has_key("groq"):
            others = has_key("gemini") or has_key("claude")
            if not others or not GROQ_SKIPPED.exists():
                self.tell("need_key", can_skip=others)
                self.key_ready.wait()

    def install_line(self):
        """Makes a function that turns each line install_deps.py prints into progress for the window."""
        sizes, done = {}, set()  # uv's big downloads in MB, and the ones that are in

        def line_printed(line):
            if m := re.match(r"Downloading (\S+) \(([\d.]+)([KMG])iB\)", line):  # uv
                sizes[m[1]] = float(m[2]) * {"K": 1 / 1024, "M": 1, "G": 1024}[m[3]]
            elif (m := re.match(r"Downloaded (\S+)", line)) and m[1] in sizes:  # uv
                done.add(m[1])
            elif line.startswith("Prepared "):  # uv
                self.tell("step", text="Installing the parts", part=1.0)
                return
            elif m := re.match(r"Installing collected packages: (.+)", line):  # pip, if uv didn't work
                self.tell("step", text=f"Installing {m[1].count(',') + 1} parts. This can take a few minutes")
                return
            elif m := re.match(r"Collecting ([\w.-]+)", line):  # pip
                self.tell("step", text=f"Downloading the parts I need: {m[1]}")
                return
            else:
                return
            total, got = sum(sizes.values()), sum(sizes[name] for name in done)
            self.tell("step", text=f"Downloading the parts I need: {got:.0f} of {total:.0f} MB", part=got / total)
        return line_printed

    def run_steward(self):
        self.tell("step", text="Waking up")
        proc = self.start_program([VENV_PYTHON, "-u", "steward.py", "--window"], stdin=subprocess.PIPE)
        for line in proc.stdout:
            text, mark, message = line.rstrip("\r\n").partition(MARK)
            if text.strip():
                self.tell("log", text=text)
            if mark:
                try:
                    message = json.loads(message)
                    kind = message.pop("kind")
                except (ValueError, KeyError, AttributeError):
                    continue
                self.tell(kind, **message)
        code = proc.wait()
        if not self.closing:
            if code == 0:
                self.tell("goodbye")
            else:
                self.tell("failed", text="I stopped unexpectedly.")

    def send(self, kind, **data):
        """Send something to Steward (see window_link.py)."""
        try:
            self.proc.stdin.write(json.dumps({"kind": kind, **data}) + "\n")
            self.proc.stdin.flush()
        except (AttributeError, OSError, ValueError):
            pass  # he isn't running

    def awake(self) -> bool:
        """Is Steward himself running (not just his installer)?"""
        proc = self.proc
        return bool(proc and proc.stdin and proc.poll() is None)

    def stop(self):
        with self.lock:
            self.closing = True
            proc = self.proc
        if not proc or proc.poll() is not None:
            return
        if not proc.stdin:
            # Still installing. Its helpers must stop too, or they'd get in the way of the next start.
            if WINDOWS:
                subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
            else:
                os.killpg(proc.pid, signal.SIGTERM)
            return
        self.send("quit")
        try:
            proc.wait(timeout=1.5)
        except subprocess.TimeoutExpired:
            proc.terminate()  # not its helpers: those can be apps he opened for you


def ready_picture(size, *file) -> dict:
    """Run pasted.py: the picture that was copied, or a preview of the given file. See there for the answer."""
    try:
        r = subprocess.run([str(VENV_PYTHON), "pasted.py", str(size), *file], cwd=HERE, stdin=subprocess.DEVNULL,
                           capture_output=True, encoding="utf-8", errors="replace", timeout=30,
                           env=dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8"),
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode == 0:
            return json.loads(r.stdout)
        log = r.stderr
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        log = f"{type(e).__name__}: {e}"
    return {"problem": "I couldn't get that picture. The reason is in Details.", "log": f"[window] {log}"}


def foreground():
    """Windows' number for the window that has the keyboard."""
    import ctypes
    find = ctypes.windll.user32.GetForegroundWindow
    find.restype = ctypes.c_void_p
    return find()


def watch_hotkey(pressed):
    """Windows only: call pressed() when config.OPEN_HOTKEY is pressed in any program.
    Normally Steward's Start menu shortcut already has that key combo, which also works while he's closed
    (see make_shortcut.py). Windows gives it to one of them, so this only helps when the shortcut is gone."""
    import ctypes
    from ctypes import wintypes
    *mods, key = config.OPEN_HOTKEY.lower().replace("<", "").replace(">", "").split("+")
    codes = {"alt": 1, "ctrl": 2, "shift": 4}
    if len(key) != 1 or not key.isalnum() or not all(m in codes for m in mods) or not {"alt", "ctrl"} & set(mods):
        return
    if not ctypes.windll.user32.RegisterHotKey(None, 1, sum(codes[m] for m in set(mods)) | 0x4000, ord(key.upper())):
        return
    message = wintypes.MSG()
    while ctypes.windll.user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
        if message.message == 0x0312:  # the key combo
            pressed()


# ================================================================ DRAWING ===
# Tk's own circles and corners look jagged, so these make small smooth pictures instead.

def rgb(colour):
    return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))


def mix(a, b, t):
    """Colour a, moved a part t (0 to 1) of the way to b."""
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def png(width, height, rows):
    """A PNG file from rows of RGB bytes."""
    def part(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    return (b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + part(b"IDAT", zlib.compress(b"".join(b"\0" + r for r in rows), 1)) + part(b"IEND", b""))


def rounded(width, height, radius, fill, behind, edge=None):
    """A filled box with round corners, on the colour `behind`. `edge` adds a thin outline."""
    fill, behind, edge = rgb(fill), rgb(behind), rgb(edge or fill)
    radius = min(radius, width // 2, height // 2)

    def corner(x, y):
        d = radius - math.hypot(radius - x - 0.5, radius - y - 0.5)  # how far inside the round edge
        return mix(mix(behind, edge, min(1, max(0, d + 0.5))), fill, min(1, max(0, d - 0.8)))
    top = []
    for y in range(radius):
        left = [corner(x, y) for x in range(radius)]
        middle = bytes(edge if y == 0 else fill) * (width - 2 * radius)
        top.append(b"".join(map(bytes, left)) + middle + b"".join(map(bytes, reversed(left))))
    side = bytes(edge) + bytes(fill) * (width - 2) + bytes(edge)
    return png(width, height, top + [side] * (height - 2 * radius) + top[::-1])


def disc(size, colour_at):
    """A round picture. colour_at(distance from the middle) gives the colour."""
    table = [bytes(colour_at(i / 4)) for i in range(int(size * 0.7072 * 4) + 8)]
    half = size / 2
    rows = [b"".join(table[int(math.hypot(x + 0.5 - half, y + 0.5 - half) * 4)] for x in range(size))
            for y in range((size + 1) // 2)]
    return png(size, size, rows + rows[:size // 2][::-1])


def trash_can(size, ink, fill, behind):
    """A trash can in a round-cornered box, for the list of chats."""
    ink, fill, behind = rgb(ink), rgb(fill), rgb(behind)

    def near(x, y, x1, y1, x2, y2):  # how far from this line
        t = max(0, min(1, ((x - x1) * (x2 - x1) + (y - y1) * (y2 - y1)) / ((x2 - x1) ** 2 + (y2 - y1) ** 2)))
        return math.hypot(x - x1 - t * (x2 - x1), y - y1 - t * (y2 - y1))

    # On a square of 32: the lid, its handle, the can, and two stripes on it.
    lines = [(9, 11, 23, 11), (13.5, 10.5, 13.5, 8), (13.5, 8, 18.5, 8), (18.5, 8, 18.5, 10.5),
             (10.8, 11, 11.8, 24), (11.8, 24, 20.2, 24), (20.2, 24, 21.2, 11), (14.4, 14.5, 14.6, 20.5), (17.6, 14.5, 17.4, 20.5)]
    k, rows = size / 32, []
    for py in range(size):
        row = bytearray()
        for px in range(size):
            x, y = (px + 0.5) / k, (py + 0.5) / k
            edge = 7 - math.hypot(max(0, abs(x - 16) - 9), max(0, abs(y - 16) - 9))  # how far inside the box
            line = 0.85 - min(near(x, y, *each) for each in lines)
            colour = mix(behind, fill, max(0, min(1, edge * k + 0.5)))
            row += bytes(mix(colour, ink, max(0, min(1, line * k + 0.5))))
        rows.append(bytes(row))
    return png(size, size, rows)


def icon_pictures():
    """The pictures inside steward.ico, biggest last."""
    data = (HERE / "steward.ico").read_bytes()
    for i in range(struct.unpack_from("<H", data, 4)[0]):
        length, start = struct.unpack_from("<II", data, 6 + 16 * i + 8)
        if data[start:start + 4] == b"\x89PNG":
            yield data[start:start + length]


# ================================================================ WINDOW ===

def shorten(text: str) -> str:
    """A long message as it's shown in the chat."""
    if len(text) <= 700 and text.count("\n") <= 11:
        return text
    return "\n".join(text[:700].split("\n")[:12]).rstrip() + f"...\n({len(text):,} letters in all)"


def make_window_class():
    """The window needs tkinter, which some Pythons don't have, so it's only loaded here."""
    import tkinter as tk
    from tkinter import filedialog, font as tkfont, messagebox

    class Pill(tk.Canvas):
        """A round button. Works with the mouse, and with Tab and Space or Enter."""

        def __init__(self, parent, app, text, command, fill=PANEL, ink=INK, small=False):
            super().__init__(parent, bg=parent["bg"], highlightthickness=0, takefocus=1, cursor="hand2")
            self.app, self.command, self.small = app, command, small
            self.enabled, self.over, self.focused = True, False, False
            for event, action in (("<Enter>", lambda e: self.show(over=True)), ("<Leave>", lambda e: self.show(over=False)),
                                  ("<FocusIn>", lambda e: self.show(focused=True)),
                                  ("<FocusOut>", lambda e: self.show(focused=False)),
                                  ("<ButtonRelease-1>", self.press), ("<space>", self.press), ("<Return>", self.press)):
                self.bind(event, action)
            self.set(text, fill, ink)

        def set(self, text, fill=None, ink=None, enabled=True):
            self.text, self.enabled = text, enabled
            self.fill, self.ink = fill or self.fill, ink or self.ink
            font = self.app.font(13 if self.small else 15, "bold")
            s = self.app.s
            self.size = (font.measure(text) + s(26 if self.small else 36), s(32 if self.small else 42))
            self.configure(width=self.size[0], height=self.size[1])
            self.show()

        def show(self, over=None, focused=None):
            self.over = self.over if over is None else over
            self.focused = self.focused if focused is None else focused
            fill = "#%02x%02x%02x" % (mix(rgb(self.fill), rgb(INK), 0.12 if self.over else 0) if self.enabled
                                      else mix(rgb(self.fill), rgb(self["bg"]), 0.7))
            w, h = self.size
            self.delete("all")
            self.picture = self.app.box(w, h, h // 2, fill, self["bg"], SILVER if self.focused else None)
            self.create_image(0, 0, image=self.picture, anchor="nw")
            self.create_text(w // 2, h // 2, text=self.text, font=self.app.font(13 if self.small else 15, "bold"),
                             fill=self.ink if self.enabled else "#%02x%02x%02x" % mix(rgb(SOFT), rgb(self["bg"]), 0.5))

        def press(self, event=None):
            if self.enabled:
                self.command()
            return "break"

    class Field(tk.Canvas):
        """A round box to type in, with grey example text while it's empty."""

        def __init__(self, parent, app, hint, on_enter, secret=False):
            super().__init__(parent, bg=parent["bg"], highlightthickness=0, height=app.s(46), width=app.s(120))
            self.app, self.hint, self.showing_hint = app, hint, False
            self.dots = "\u2022" if secret else ""
            self.entry = self.make_entry(font=app.font(15), bg=DEEP, fg=INK, insertbackground=INK, bd=0,
                                         highlightthickness=0, selectbackground=RED, selectforeground=INK)
            self.menu = tk.Menu(self, tearoff=0)
            for label in ("Cut", "Copy", "Paste"):
                if label == "Paste" or not secret:
                    self.menu.add_command(label=label, command=lambda what=label: self.entry.event_generate(f"<<{what}>>"))
            for button in ("<Button-3>", "<Control-Button-1>") + (("<Button-2>",) if MAC else ()):
                self.entry.bind(button, self.show_menu)
            for key in ("<Return>", "<KP_Enter>"):
                self.entry.bind(key, lambda e: on_enter() or "break")
            self.entry.bind("<FocusIn>", lambda e: self.redraw(True))
            self.entry.bind("<FocusOut>", lambda e: self.redraw(False))
            self.bind("<Configure>", lambda e: self.redraw())
            self.bind("<Button-1>", lambda e: self.entry.focus_set())
            self.focused = False
            self.redraw(False)

        def make_entry(self, **look):
            return tk.Entry(self, **look)

        def content(self):
            return self.entry.get()

        def fill(self, text, hint=False):
            """Put this in the box, instead of what's there."""
            self.showing_hint = hint
            self.entry.configure(fg="#a58f88" if hint else INK, show="" if hint else self.dots)
            self.entry.delete(0, "end")
            self.entry.insert(0, text)

        def show_menu(self, event):
            self.entry.focus_set()
            self.menu.tk_popup(event.x_root, event.y_root)
            return "break"

        def redraw(self, focused=None):
            self.focused = self.focused if focused is None else focused
            if self.focused and self.showing_hint:
                self.fill("")
            elif not self.focused and not self.content():
                self.fill(self.hint, hint=True)
            self.draw()

        def draw(self, tall=46, **more):
            """tall is in the design's sizes. more is for the place the typing part gets."""
            s = self.app.s
            w, h = max(self.winfo_width(), s(80)), s(tall)
            self.delete("all")
            self.picture = self.app.box(w, h, s(23), DEEP, self["bg"], SILVER if self.focused else LINE)
            self.create_image(0, 0, image=self.picture, anchor="nw")
            self.create_window(s(18), h // 2, window=self.entry, anchor="w", width=w - s(36), **more)

        def take(self):
            text = "" if self.showing_hint else self.content().strip()
            if text:
                self.fill("")
                self.redraw()
            return text

    class MessageField(Field):
        """The box for your messages. It grows with longer text. Shift+Enter starts a new line."""
        MOST_LINES = 6

        def __init__(self, parent, app, hint, on_enter, on_paste):
            self.lines = 1
            super().__init__(parent, app, hint, on_enter)
            self.entry.bind("<Shift-Return>", lambda e: None)  # so this one does start a new line
            self.entry.bind("<Tab>", lambda e: e.widget.tk_focusNext().focus_set() or "break")
            self.entry.bind("<Shift-Tab>", lambda e: e.widget.tk_focusPrev().focus_set() or "break")
            self.entry.bind("<<Paste>>", lambda e: on_paste() or "break")
            self.entry.bind("<<Modified>>", self.changed)

        def make_entry(self, **look):
            return tk.Text(self, wrap="word", undo=True, padx=0, pady=0, height=1, **look)

        def content(self):
            return self.entry.get("1.0", "end-1c")

        def fill(self, text, hint=False):
            self.showing_hint = hint
            self.entry.configure(fg="#a58f88" if hint else INK)
            self.entry.delete("1.0", "end")
            self.entry.insert("1.0", text)
            self.entry.edit_reset()  # Ctrl+Z mustn't bring the hint back

        def paste(self, text):
            """Add text where the cursor is. Returns False if it didn't all fit."""
            self.entry.focus_set()
            self.redraw(True)
            if self.entry.tag_ranges("sel"):
                self.entry.delete("sel.first", "sel.last")
            room = max(0, LONGEST - len(self.content()))
            self.entry.insert("insert", text[:room])
            self.entry.see("insert")
            return len(text) <= room

        def changed(self, event=None):
            if self.entry.edit_modified():
                self.entry.edit_modified(False)
                self.after_idle(self.redraw)

        def draw(self):
            # How many lines it takes at this width. The part on the screen has to have that width already.
            count = self.entry.tk.call(self.entry, "count", "-displaylines", "1.0", "end-1c")
            self.lines = min(self.MOST_LINES, int(count or 0) + 1)
            line = self.app.font(15).metrics("linespace")
            tall = 46 + round((self.lines - 1) * line / self.app.zoom)
            if int(self["height"]) != self.app.s(tall):
                self.configure(height=self.app.s(tall))
            super().draw(tall, height=self.lines * line)
            if self.lines < self.MOST_LINES:
                self.entry.yview_moveto(0)

    class Chat(tk.Frame):
        """The conversation, as bubbles. Right-click a bubble to copy it."""

        def __init__(self, parent, app):
            super().__init__(parent, bg=BG)
            self.app, self.messages, self.redo = app, [], None
            self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0, yscrollcommand=self.moved)
            self.bar = tk.Canvas(self, bg=BG, highlightthickness=0, width=app.s(10))
            self.bar.pack(side="right", fill="y")
            self.canvas.pack(side="left", fill="both", expand=True)
            self.bottom, self.seen = app.s(8), (0.0, 1.0)
            self.canvas.bind("<Configure>", self.resized)
            self.bar.bind("<Button-1>", self.drag)
            self.bar.bind("<B1-Motion>", self.drag)
            for w in (self.canvas, self.bar):
                w.bind("<MouseWheel>", lambda e: self.scroll(-e.delta / (120 if WINDOWS else 1 if MAC else 120)))
                w.bind("<Button-4>", lambda e: self.scroll(-1))
                w.bind("<Button-5>", lambda e: self.scroll(1))
            self.menu = tk.Menu(self, tearoff=0)

        def scroll(self, steps):
            self.canvas.yview_scroll(int(steps * 3) or (1 if steps > 0 else -1), "units")

        def moved(self, first, last):
            self.seen = float(first), float(last)
            self.bar.delete("all")
            h = self.bar.winfo_height()
            if self.seen[1] - self.seen[0] < 0.999:
                x = self.app.s(5)
                self.bar.create_line(x, h * self.seen[0] + x, x, h * self.seen[1] - x, fill=LINE, width=self.app.s(5),
                                     capstyle="round")

        def drag(self, event):
            size = self.seen[1] - self.seen[0]
            self.canvas.yview_moveto(event.y / max(1, self.bar.winfo_height()) - size / 2)

        def resized(self, event):
            if self.redo:
                self.after_cancel(self.redo)
            self.redo = self.after(60, self.draw_all)

        def add(self, who, text, copy=None, preview=None):
            """who: "you", "said" (Steward) or "note". copy is a button below it: its label, and what to copy or do. preview is a small picture to show above it."""
            message = {"who": who, "text": text, "copy": copy, "faint": False, "preview": preview}
            self.messages.append(message)
            if len(self.messages) > 200:
                del self.messages[:50]
                self.draw_all()
            else:
                self.draw(message)
                self.to_end()
            return message

        def clear(self):
            self.messages.clear()
            self.draw_all()

        def draw_all(self):
            self.redo = None
            self.canvas.delete("all")
            self.bottom = self.app.s(8)
            for message in self.messages:
                self.draw(message)
            self.to_end()

        def to_end(self):
            self.canvas.configure(scrollregion=(0, 0, 1, max(self.bottom, self.canvas.winfo_height())),
                                  yscrollincrement=self.app.s(14))
            self.canvas.yview_moveto(1)

        def draw(self, message):
            s, c, who = self.app.s, self.canvas, message["who"]
            width = max(c.winfo_width(), s(200))
            if message["preview"]:
                c.create_image(width - s(8), self.bottom, image=message["preview"], anchor="ne")
                self.bottom += message["preview"].height() + s(6)
                if not message["text"]:
                    self.bottom += s(4)
                    return
            long_note = who == "note" and "\n" in message["text"]
            bubble = who != "note" or long_note
            pad_x, pad_y = (s(15), s(10)) if bubble else (0, s(2))
            room = width - s(32) if who == "note" else int((width - s(24)) * 0.84)
            ink = SOFT if who == "note" else INK
            if message["faint"]:
                ink = "#a58f88"
            text = c.create_text(0, 0, text=message["text"], anchor="nw", width=room - 2 * pad_x, fill=ink,
                                 font=self.app.font(13 if who == "note" else 15),
                                 justify="left" if bubble else "center")
            x1, y1, x2, y2 = c.bbox(text)
            w, h = x2 - x1 + 2 * pad_x, y2 - y1 + 2 * pad_y
            x = width - s(8) - w if who == "you" else s(16) if bubble else (width - w) // 2
            y = self.bottom
            parts = [text]
            if bubble:
                fill = BG if message["faint"] or long_note else "#6b1f2c" if who == "you" else PANEL
                message["picture"] = self.app.box(w, h, s(17), fill, BG, LINE if fill == BG else None)
                parts.append(c.create_image(x, y, image=message["picture"], anchor="nw"))
            c.coords(text, x + pad_x, y + pad_y)
            c.tag_raise(text)
            for part in parts:
                for button in ("<Button-3>", "<Button-2>", "<Control-Button-1>"):
                    c.tag_bind(part, button, lambda e, m=message: self.offer_copy(e, m))
            self.bottom = y + h + s(10)
            if message["copy"]:
                label, what = message["copy"]
                pill = Pill(c, self.app, label, what if callable(what) else lambda: self.app.copy(what), small=True)
                c.create_window(s(16), self.bottom, window=pill, anchor="nw")
                self.bottom += s(42)

        def offer_copy(self, event, message):
            self.menu.delete(0, "end")
            self.menu.add_command(label="Copy", command=lambda: self.app.copy(message["text"]))
            self.menu.tk_popup(event.x_root, event.y_root)

    class Crest(tk.Canvas):
        """The round S. It glows with your voice and his, and dots go round it while he thinks."""
        SIZE = 168

        def __init__(self, parent, app):
            self.app, self.size = app, app.s(self.SIZE)
            super().__init__(parent, bg=BG, highlightthickness=0, width=self.size, height=self.size)
            self.pictures = {}
            self.picture = self.create_image(0, 0, anchor="nw")
            self.letter = self.create_text(self.size // 2, self.size // 2, fill="#e9edf1",
                                           font=app.font(58, "bold", "title"), text="S")
            dot, r = app.s(9), app.s(9) / 2
            self.dot = tk.PhotoImage(data=disc(dot, lambda d: mix(rgb(CREAM), rgb(BG), min(1, max(0, d - r + 1)))))
            self.dots = [self.create_image(-50, -50, image=self.dot) for _ in range(3)]
            self.level = self.target = 0.0
            self.colour, self.busy, self.shown = SILVER, False, None
            self.tick()

        def frame(self, colour, step):
            if (colour, step) not in self.pictures:
                k = self.size / self.SIZE
                back, middle, dark, rim, glow = rgb(BG), rgb("#6b1f2c"), rgb("#4f121d"), rgb(SILVER), rgb(colour)
                reach = 7 + step * 2.6

                def colour_at(d):
                    d /= k
                    if d < 47:
                        c = mix(middle, dark, d / 47)
                        return mix(c, rim, min(1, max(0, (d - 45.5) * k))) if d > 45 else c
                    if d < 50:
                        return mix(rim, mix(back, glow, 0.55), min(1, max(0, (d - 48.5) * k)))
                    return mix(back, glow, 0.55 * max(0, 1 - (d - 50) / reach) ** 1.8)
                self.pictures[colour, step] = tk.PhotoImage(data=disc(self.size, colour_at))
            return self.pictures[colour, step]

        def tick(self):
            self.level += (self.target - self.level) * (0.5 if self.target > self.level else 0.2)
            self.target *= 0.8
            want = self.colour, round(self.level * 9)
            if want != self.shown:
                self.shown = want
                self.itemconfigure(self.picture, image=self.frame(*want))
            for i, dot in enumerate(self.dots):
                if self.busy:
                    a = time.time() * 3.2 + i * 0.42
                    r = self.size * 64 / self.SIZE
                    self.coords(dot, self.size / 2 + r * math.cos(a), self.size / 2 + r * math.sin(a))
                else:
                    self.coords(dot, -50, -50)
            self.after(40, self.tick)

    class Icon(tk.Toplevel):
        """The little round S that stays on top of everything, at the top right of the screen. Click it to open
        or close the window, drag it to move it, right-click it for more. Its ring shows what he's doing."""
        SIZE = 52
        SEE_THROUGH = "#010203"  # Windows leaves out everything in this colour
        AWAY = -9000  # off the screen. Hiding it properly could take the keyboard away from what you're doing

        def __init__(self, app):
            super().__init__(app, bg=DEEP)
            self.app, self.size, self.pictures = app, app.s(self.SIZE), {}
            self.withdraw()
            self.overrideredirect(True)  # no title bar, and not on the taskbar
            behind = DEEP
            try:
                if WINDOWS:
                    self.attributes("-transparentcolor", self.SEE_THROUGH)
                    behind = self.SEE_THROUGH
                elif MAC:
                    self.attributes("-transparent", True)
                    behind = "systemTransparent"
            except tk.TclError:
                pass  # then it's a round S on a small dark square
            self.configure(bg=behind)
            self.canvas = tk.Canvas(self, bg=behind, highlightthickness=0, width=self.size, height=self.size, cursor="hand2")
            self.canvas.pack()
            half = self.size / 2
            self.picture = self.canvas.create_image(0, 0, anchor="nw")
            self.letter = self.canvas.create_text(half, half, fill="#e9edf1", font=app.font(22, "bold", "title"))
            reach = self.size * 0.2
            self.slash = self.canvas.create_line(half - reach, half + reach, half + reach, half - reach, fill="#ff8f8f",
                                                 width=app.s(3), capstyle="round", state="hidden")  # microphone off
            self.menu = tk.Menu(self, tearoff=0)
            self.pressed = self.dragged = self.at = None  # at: where it was put last
            self.window = self.before = self.other = None  # see look_who
            self.canvas.bind("<Button-1>", self.press)
            self.canvas.bind("<B1-Motion>", self.drag)
            self.canvas.bind("<ButtonRelease-1>", self.release)
            for button in ("<Button-3>", "<Control-Button-1>") + (("<Button-2>",) if MAC else ()):
                self.canvas.bind(button, self.show_menu)
            self.place_it()
            self.deiconify()
            self.attributes("-topmost", True)
            self.leave_keyboard()
            self.tick()

        def leave_keyboard(self):
            """Windows: when another window closes, the keyboard mustn't go to the icon."""
            if WINDOWS:
                import ctypes
                self.update_idletasks()
                user32 = ctypes.windll.user32
                user32.GetAncestor.restype = ctypes.c_void_p
                self.window = user32.GetAncestor(ctypes.c_void_p(self.winfo_id()), 2)
                window = ctypes.c_void_p(self.window)
                user32.SetWindowLongW(window, -20, user32.GetWindowLongW(window, -20) | 0x08000000 | 0x80)
            self.canvas.bind("<Enter>", self.look_who)

        def look_who(self, event=None):
            """Remember which window has the keyboard: on Windows a click on the icon still takes it for a moment."""
            now = foreground() if WINDOWS else None
            if now and now != self.window:
                self.before = now
                if now != self.app.handle():
                    self.other = now

        def give_back(self):
            """Windows gives the keyboard to the icon when it's clicked, or when Steward's window closes.
            Pass it on to the program you were in, so you can just go on typing there."""
            if WINDOWS and foreground() in (None, self.window):
                import ctypes
                user32 = ctypes.windll.user32
                to = ctypes.c_void_p(self.before if self.app.is_open() else self.other)
                if to and user32.IsWindowVisible(to) and not user32.IsIconic(to):
                    # In a thread, because Windows talks to this window meanwhile.
                    threading.Thread(target=user32.SetForegroundWindow, args=(to,), daemon=True).start()

        def place(self):
            """Where it belongs: where you dragged it, or the top right, below the buttons of a full-size window."""
            try:
                x, y = map(int, ICON_PLACE.read_text().split())
                if self.on_screen(x + self.size // 2, y + self.size // 2):
                    return x, y
            except (OSError, ValueError):
                pass
            return self.winfo_screenwidth() - self.size - self.app.s(24), self.app.s(104)

        def on_screen(self, x, y):
            if WINDOWS:  # there can be more screens
                import ctypes
                from ctypes import wintypes
                find = ctypes.windll.user32.MonitorFromPoint
                find.argtypes, find.restype = (wintypes.POINT, wintypes.DWORD), ctypes.c_void_p
                return bool(find(wintypes.POINT(x, y), 0))
            return 0 <= x < self.winfo_screenwidth() and 0 <= y < self.winfo_screenheight()

        def place_it(self):
            """It's away while he uses the mouse or takes a picture of the screen, so it can't be in the way."""
            x, y = (self.AWAY, self.AWAY) if self.app.working or self.app.hidden else self.place()
            if (x, y) != self.at:  # asking twice in a row can go wrong on Linux
                self.at = x, y
                self.geometry(f"{self.size}x{self.size}+{x}+{y}")

        def press(self, event):
            self.pressed = event.x_root, event.y_root, self.winfo_x(), self.winfo_y()
            self.dragged = None

        def drag(self, event):
            if not self.pressed:
                return
            across, down = event.x_root - self.pressed[0], event.y_root - self.pressed[1]
            if self.dragged or math.hypot(across, down) > self.app.s(6):  # a shaky click isn't a drag
                self.dragged = self.pressed[2] + across, self.pressed[3] + down
                self.at = self.dragged
                self.geometry("+%d+%d" % self.at)

        def release(self, event):
            pressed, self.pressed = self.pressed, None
            if not pressed:
                return
            if not self.dragged:
                self.app.open_or_close(front=WINDOWS and foreground() == self.window and self.before == self.app.handle())
                return
            self.give_back()
            try:
                ICON_PLACE.write_text("%d %d" % self.dragged)
            except OSError:
                pass  # then it's back in its old place next time
            self.place_it()

        def show_menu(self, event):
            app, self.pressed = self.app, None
            self.menu.delete(0, "end")
            self.menu.add_command(label="Close the window" if app.is_open() else "Open", command=app.close_up if app.is_open() else app.on_show)
            if app.has_mic:
                self.menu.add_command(label="Switch the microphone off" if app.mic else "Switch the microphone on",
                                      command=app.switch_mic, state="normal" if app.ready else "disabled")
            self.menu.add_separator()
            self.menu.add_command(label="Switch Steward off", command=app.close)
            self.menu.tk_popup(event.x_root, event.y_root)
            self.after(200, self.give_back)
            return "break"

        def ring(self, colour):
            if colour not in self.pictures:
                edge = self.size / 2
                back = rgb(self.SEE_THROUGH if WINDOWS else DEEP)
                middle, dark, line, ring = rgb("#6b1f2c"), rgb("#4f121d"), rgb(DEEP), rgb(colour)
                thick = self.app.s(4)

                def colour_at(d):
                    if d >= edge - 0.5:
                        return back
                    inside = edge - 1.5 - d  # the ring has a dark line round it, so it shows on white too
                    c = mix(middle, dark, d / edge)
                    c = mix(c, ring, min(1, max(0, thick + 0.5 - inside)))
                    return mix(c, line, min(1, max(0, 0.5 - inside)))
                self.pictures[colour] = tk.PhotoImage(data=disc(self.size, colour_at))
            return self.pictures[colour]

        def tick(self):
            """Keep it up to date. The ring blinks slowly while he thinks."""
            app = self.app
            self.look_who()
            off = app.has_mic and not app.mic and app.now != "stopped"
            colour = "#6f5a5c" if app.now == "stopped" else RED if off and app.now == "listening" else app.crest.colour
            if app.crest.busy and int(time.time() * 2) % 2:
                colour = "#6f5a5c"
            self.canvas.itemconfigure(self.picture, image=self.ring(colour))
            self.canvas.itemconfigure(self.letter, text=app.crest.itemcget(app.crest.letter, "text"))
            self.canvas.itemconfigure(self.slash, state="normal" if off else "hidden")
            if not (WINDOWS or MAC):
                self.lift()  # on Linux nothing else keeps it on top
            self.after(250, self.tick)

    class Window(tk.Tk):
        def __init__(self, events):
            super().__init__(className="Steward")
            self.withdraw()
            self.title("Steward")
            dots = self.winfo_fpixels("1i")
            self.zoom = 1.0 if MAC else max(1.0, min(3.0, dots / 96))
            families = set(tkfont.families(self))
            self.families = {
                "text": next((f for f in ("Segoe UI", "Helvetica Neue", "Noto Sans", "DejaVu Sans") if f in families), "TkDefaultFont"),
                "title": next((f for f in ("Georgia", "DejaVu Serif") if f in families), "TkDefaultFont")}
            self.fonts, self.boxes = {}, {}
            self.configure(bg=BG)
            try:
                self.icons = [tk.PhotoImage(data=data) for data in icon_pictures()]
                self.iconphoto(True, *reversed(self.icons))
            except Exception:
                pass  # only the little picture in the corner

            self.events, self.log = events, []
            self.now, self.question, self.question_text = "starting", 0, ""
            self.mic, self.has_mic, self.ready, self.was_minimized = True, True, False, ""  # see on_question
            self.attached, self.last_you, self.brain = None, None, "groq"  # attached: see on_picture
            self.fetching, self.send_after = False, False  # a picture is being read; you already pressed Enter
            self.early, self.watching_hotkey = [], False
            self.working, self.hidden = None, False  # see "while he uses the mouse"
            self.stopping, self.mic_switched = False, 0.0  # see switch_mic
            self.put_away, self.was_full, self.key_used = False, False, 0.0  # see "opening and closing the window"
            self.build()
            width, height = self.s(460), min(self.s(740), self.winfo_screenheight() - self.s(120))
            self.geometry(f"{width}x{height}+{self.winfo_screenwidth() - width - self.s(92 if config.SCREEN_ICON else 40)}"
                          f"+{max(0, (self.winfo_screenheight() - height) // 2 - self.s(40))}")
            self.minsize(self.s(400), self.s(520))
            self.protocol("WM_DELETE_WINDOW", self.close)
            self.bind("<Escape>", lambda e: self.stop())
            self.bind("<<Paste>>", self.paste_anywhere)
            self.dark_title_bar()
            self.deiconify()
            self.icon = Icon(self) if config.SCREEN_ICON else None
            self.field.entry.focus_set()  # you can type while he wakes up
            # A new chat every time the window opens. Steward gets its number too (see chat_history.py).
            chat_history.CHAT = os.environ["STEWARD_CHAT"] = str(time.time_ns())
            if chat_history.last_chat():
                self.chat.add("note", "New chat. The old ones are under History.", ("Open last chat", self.open_last_chat))
            self.behind = Behind(self.events)
            self.behind.start()
            self.read_events()

        # ---- small helpers ----
        def s(self, size):
            """A size in the design, turned into pixels on this screen."""
            return round(size * self.zoom)

        def font(self, size, weight="normal", kind="text"):
            key = size, weight, kind
            if key not in self.fonts:
                self.fonts[key] = tkfont.Font(self, family=self.families[kind], size=-self.s(size), weight=weight)
            return self.fonts[key]

        def box(self, *look):
            if look not in self.boxes:
                if len(self.boxes) > 300:
                    self.boxes.clear()  # anything still on the screen keeps its own picture
                self.boxes[look] = tk.PhotoImage(data=rounded(*look))
            return self.boxes[look]

        def copy(self, text):
            self.clipboard_clear()
            self.clipboard_append(text)

        def label(self, parent, text="", size=15, colour=INK, weight="normal", kind="text", **more):
            return tk.Label(parent, text=text, bg=parent["bg"], fg=colour, font=self.font(size, weight, kind), **more)

        def dark_title_bar(self):
            if not WINDOWS:
                return
            try:
                import ctypes
                self.update_idletasks()
                window = ctypes.windll.user32.GetParent(self.winfo_id())
                r, g, b = rgb(BG)
                for what, value in ((20, 1), (35, b << 16 | g << 8 | r)):  # dark buttons; the bar in our colour
                    ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(window), what,
                                                               ctypes.byref(ctypes.c_int(value)), 4)
            except Exception:
                pass  # older Windows

        # ---- the pages ----
        def build(self):
            s = self.s
            self.pages = {name: tk.Frame(self, bg=BG) for name in ("talk", "brain", "details", "history", "work")}

            talk = self.pages["talk"]
            top = tk.Frame(talk, bg=BG)
            top.pack(fill="x", padx=s(14), pady=(s(12), 0))
            Pill(top, self, "Details", lambda: self.page("details"), small=True).pack(side="right")
            self.brain_button = Pill(top, self, "Brain", self.open_brain, small=True)
            self.brain_button.pack(side="right", padx=(0, s(8)))
            Pill(top, self, "History", lambda: self.page("history"), small=True).pack(side="right", padx=(0, s(8)))
            self.name = self.label(top, "Steward", 24, weight="bold", kind="title")
            self.name.pack(side="left")  # after the buttons, so a long name can't push them out

            self.crest = Crest(talk, self)
            self.crest.pack()
            self.status = self.label(talk, "", 15, SOFT, wraplength=s(400))
            self.status.pack(pady=(0, s(8)))
            self.bar = tk.Canvas(talk, bg=BG, highlightthickness=0, width=s(240), height=s(10))  # while downloading
            self.clocks = self.label(talk, "", 24, CREAM, "bold", wraplength=s(420))  # only there while a timer runs

            under = tk.Frame(talk, bg=BG)
            under.pack(side="bottom", fill="x", padx=s(14), pady=(s(6), s(14)))
            if config.OPEN_HOTKEY:
                keys = config.OPEN_HOTKEY.replace("<", "").replace(">", "").title()  # "Ctrl+Shift+G"
                self.label(under, f"Press {keys} in any program to open or close me", 13, SOFT).pack(side="bottom", pady=(s(10), 0))
            buttons = tk.Frame(under, bg=BG)
            buttons.pack(side="bottom", fill="x", pady=(s(10), 0))
            self.picture_button = Pill(buttons, self, "Add picture", self.add_picture, small=True)
            self.picture_button.pack(side="left", padx=(0, s(8)))
            self.ding_button = Pill(buttons, self, "Ding on", self.switch_ding, small=True)  # see on_turn_sound
            self.mic_button = Pill(buttons, self, "Mic on", self.switch_mic, fill=CREAM, ink=DEEP, small=True)
            self.mic_button.pack(side="right")
            line = tk.Frame(under, bg=BG)
            line.pack(side="bottom", fill="x")
            self.send_button = Pill(line, self, "Send", self.send_typed, fill=CREAM, ink=DEEP)
            self.send_button.pack(side="right", anchor="s", padx=(s(8), 0), pady=s(2))
            self.field = MessageField(line, self, "Type or paste here", self.send_typed, self.paste)
            self.field.pack(side="left", fill="x", expand=True)
            self.preview = tk.Label(under, bg=BG, bd=0)  # the picture that goes with your next message
            self.asking = tk.Frame(under, bg=BG)  # Yes and No, or Try again
            self.asking.pack(side="bottom", fill="x")

            self.chat = Chat(talk, self)
            self.chat.pack(fill="both", expand=True, padx=(0, s(4)))

            details = self.pages["details"]
            top = tk.Frame(details, bg=BG)
            top.pack(fill="x", padx=s(14), pady=s(12))
            self.label(top, "Details", 24, weight="bold", kind="title").pack(side="left")
            Pill(top, self, "Back", lambda: self.page("talk"), fill=CREAM, ink=DEEP, small=True).pack(side="right")
            Pill(top, self, "Copy all", lambda: self.copy("\n".join(self.log)), small=True).pack(side="right", padx=s(8))
            self.label(details, "Everything Steward does behind the scenes. If something goes wrong, the reason is here.",
                       13, SOFT, wraplength=s(420), justify="left").pack(anchor="w", padx=s(16))
            self.log_box = tk.Text(details, bg=DEEP, fg=SOFT, font=self.font(12), wrap="word", bd=0, padx=s(12), pady=s(10),
                                   highlightthickness=0, state="disabled", spacing3=s(3), selectbackground=RED)
            self.log_box.pack(fill="both", expand=True, padx=s(14), pady=s(12))

            history = self.pages["history"]
            top = tk.Frame(history, bg=BG)
            top.pack(fill="x", padx=s(14), pady=s(12))
            self.history_title = self.label(top, "History", 24, weight="bold", kind="title")
            self.history_title.pack(side="left")
            Pill(top, self, "Back", self.leave_history, fill=CREAM, ink=DEEP, small=True).pack(side="right")
            self.delete_button = Pill(top, self, "Delete all", self.delete_history, small=True)
            self.delete_button.pack(side="right", padx=s(8))
            self.label(history, "Click a chat to read it, or its trash can to delete it. They're saved only on this computer. You can also ask about them, like "
                                "\"what did I ask you yesterday?\"",
                       13, SOFT, wraplength=s(360), justify="left").pack(anchor="w", padx=s(16))
            box = tk.Frame(history, bg=DEEP)
            box.pack(fill="both", expand=True, padx=s(14), pady=s(12))
            bar = tk.Scrollbar(box, bg=LINE, troughcolor=DEEP, activebackground=SILVER, bd=0, highlightthickness=0)
            bar.pack(side="right", fill="y")
            self.history_box = tk.Text(box, bg=DEEP, fg=INK, font=self.font(14), wrap="word", bd=0, padx=s(12), pady=s(10),
                                       highlightthickness=0, state="disabled", spacing3=s(6), selectbackground=RED,
                                       yscrollcommand=bar.set)
            self.history_box.pack(side="left", fill="both", expand=True)
            bar.configure(command=self.history_box.yview)
            self.history_box.tag_configure("day", font=self.font(15, "bold"), foreground=CREAM, spacing1=s(12))
            self.history_box.tag_configure("title", foreground=INK, spacing1=s(6), spacing3=0)
            self.history_box.tag_configure("time", font=self.font(12), foreground=SOFT, spacing3=s(6))
            # The trash cans line up on the right, however wide the window is.
            self.history_box.bind("<Configure>", lambda e: self.history_box.tag_configure(
                "time", tabs=(max(1, e.width - 2 * s(12)), "right")))
            # A trash can: in the list, on the row under the mouse, and under the mouse itself.
            self.trash = [tk.PhotoImage(data=trash_can(s(30), *look))
                          for look in ((SOFT, DEEP, DEEP), (INK, PANEL, PANEL), (CREAM, RED, PANEL))]
            self.history_box.tag_configure("who", font=self.font(12, "bold"), foreground=SILVER, spacing1=s(4), spacing3=0)

            work = self.pages["work"]  # the small panel while he uses the mouse and keyboard
            self.label(work, "Using your mouse and keyboard", 14, SOFT).pack(anchor="w", padx=s(16), pady=(s(12), 0))
            self.time_left = self.label(work, "", 24, CREAM, "bold")
            self.time_left.pack(anchor="w", padx=s(16))
            self.work_step = self.label(work, "", 14, wraplength=s(320), justify="left")
            self.work_step.pack(anchor="w", padx=s(16), pady=(s(4), s(10)))
            row = tk.Frame(work, bg=BG)
            row.pack(side="bottom", fill="x", padx=s(16), pady=(0, s(12)))
            Pill(row, self, "Stop", self.stop, fill=RED, small=True).pack(side="right")
            self.label(row, "Move the mouse away to take over.", 12, SOFT).pack(side="left")
            line = tk.Frame(work, bg=BG)
            line.pack(side="bottom", fill="x", padx=s(16), pady=(0, s(10)))
            Pill(line, self, "Send", self.send_from_panel, fill=CREAM, ink=DEEP).pack(side="right", padx=(s(8), 0))
            self.work_field = Field(line, self, "Type to me here", self.send_from_panel)
            self.work_field.pack(side="left", fill="x", expand=True)
            self.used_panel = 0.0  # when you last typed in it, see typing_in_panel()
            self.panel_since = 0.0  # when the box got the keyboard
            for event in ("<Key>", "<Button-1>", "<FocusIn>", "<<Paste>>"):
                self.work_field.entry.bind(event, self.panel_used, add="+")
            self.work_asking = tk.Frame(work, bg=BG)  # Yes and No
            self.work_asking.pack(side="bottom", fill="x", padx=s(16))

            self.current_page = None
            self.page("talk")

        def page(self, name):
            if self.working and name != "work":
                self.working["page"] = name  # for when he's done
                return
            if self.current_page:
                self.pages[self.current_page].pack_forget()
            self.current_page = name
            self.pages[name].pack(fill="both", expand=True)
            if name == "details":
                self.fill_log()
            elif name == "history":
                self.fill_history()

        def fill_history(self):
            """The list of chats, the newest first. Click one to read it, or its trash can to delete it."""
            box, chats, day = self.history_box, chat_history.chats(), ""
            self.reading = None
            self.history_title.configure(text="History")
            for tag in box.tag_names():
                if tag.startswith("chat"):
                    box.tag_delete(tag)
            box.configure(state="normal", cursor="arrow")
            box.delete("1.0", "end")
            for number, chat in enumerate(reversed(chats)):
                if chat_history.day_name(chat[0]["t"]) != day:
                    day = chat_history.day_name(chat[0]["t"])
                    box.insert("end", day + "\n", "day")
                tag, now = f"chat{number}", chat[0]["chat"] == chat_history.CHAT
                box.insert("end", chat_history.title(chat) + "\n", ("title", tag),
                           f"{chat_history.clock(chat[0]['t'])}{', this chat' if now else ''}\t", ("time", tag))
                trash, can = f"chat-trash{number}", box.image_create("end", image=self.trash[0], align="center")
                box.tag_add("time", "end-2c")
                box.tag_add(trash, "end-2c")
                box.insert("end", "\n", ("time", tag))

                def light(on, over_can=False, tag=tag, trash=trash, can=can):
                    for each in (tag, trash):
                        box.tag_configure(each, background=PANEL if on else "")
                    box.image_configure(can, image=self.trash[2 if over_can else 1 if on else 0])
                    box.configure(cursor="hand2" if on else "arrow")

                box.tag_bind(tag, "<ButtonRelease-1>", lambda e, c=chat: self.read_chat(c))
                box.tag_bind(trash, "<ButtonRelease-1>", lambda e, c=chat: self.delete_chat(c))
                box.tag_bind(tag, "<Enter>", lambda e, light=light: light(True))
                box.tag_bind(trash, "<Enter>", lambda e, light=light: light(True, over_can=True))
                for each in (tag, trash):
                    box.tag_bind(each, "<Leave>", lambda e, light=light: light(False))
            if not chats:
                box.insert("end", "Nothing saved yet." if config.SAVE_CHATS else
                           "Saving chats is switched off: SAVE_CHATS in config.py.")
            box.configure(state="disabled")
            box.yview_moveto(0)
            self.reading_chat = None
            self.delete_button.set("Delete all", enabled=bool(chats))

        def read_chat(self, chat, back="list"):
            """Show one old chat. back: where the Back button goes, "list" or "talk"."""
            box, day = self.history_box, ""
            self.reading, self.reading_chat = back, chat
            self.delete_button.set("Delete this chat")
            self.history_title.configure(text="Old chat" if chat[0]["chat"] != chat_history.CHAT else "This chat")
            box.configure(state="normal", cursor="arrow")
            box.delete("1.0", "end")
            for message in chat:
                if chat_history.day_name(message["t"]) != day:
                    day = chat_history.day_name(message["t"])
                    box.insert("end", day + "\n", "day")
                who = "You" if message["who"] == "you" else self.name["text"]
                box.insert("end", f"{who}, {chat_history.clock(message['t'])}\n", "who", message["text"] + "\n")
            box.configure(state="disabled")
            box.yview_moveto(0)

        def open_last_chat(self):
            chat = chat_history.last_chat()
            self.page("history")
            if chat:
                self.read_chat(chat, back="talk")

        def leave_history(self):
            if self.reading == "list":
                self.fill_history()
            else:
                self.page("talk")

        def delete_history(self):
            """The Delete button: the chat you're reading, or in the list all of them."""
            if self.reading_chat:
                self.delete_chat(self.reading_chat)
            elif self.really_delete("Do you really want to delete all your saved chats?\n\n"
                                    "I'll also forget everything I've learned about you. They can't be brought back."):
                self.delete_chats(None)

        def delete_chat(self, chat):
            if self.really_delete(f'Do you really want to delete this chat?\n\n"{chat_history.title(chat)}"\n\n'
                                  "I'll also forget what I learned about you in it. It can't be brought back."):
                self.delete_chats([chat_history.key(chat)])

        def really_delete(self, question) -> bool:
            return messagebox.askyesno("Steward", question, icon="warning", default="no", parent=self)

        def delete_chats(self, keys):
            """keys: which chats (see chat_history.key), or None for all of them."""
            if self.behind.awake():  # he does it, so it can't clash with something he's just saving
                self.behind.send("delete_chats", keys=keys)
                return  # on_history_deleted() comes next
            try:
                chat_history.delete(keys)
            except OSError as e:
                messagebox.showerror("Steward", f"I couldn't delete the saved chats ({e}).", parent=self)
                return
            self.on_history_deleted(current=keys is None or chat_history.CHAT in keys)

        def fill_log(self, new=None):
            self.log_box.configure(state="normal")
            at_end = new is None or self.log_box.yview()[1] > 0.99
            if new is None:
                self.log_box.delete("1.0", "end")
                new = "\n".join(self.log) + "\n"
            self.log_box.insert("end", new)
            if at_end:
                self.log_box.see("end")
            self.log_box.configure(state="disabled")

        # ---- choosing a brain ----
        def open_brain(self, can_skip=None):
            """can_skip is None when it's opened with the button, otherwise it's part of the first start."""
            s, page = self.s, self.pages["brain"]
            self.brain_skip = can_skip
            for child in page.winfo_children():
                child.destroy()
            top = tk.Frame(page, bg=BG)
            top.pack(fill="x", padx=s(16), pady=(s(14), s(4)))
            self.label(top, "Pick a brain", 24, weight="bold", kind="title").pack(side="left")
            if can_skip is None:
                Pill(top, self, "Back", lambda: self.page("talk"), fill=CREAM, ink=DEEP, small=True).pack(side="right")
            elif can_skip:
                Pill(top, self, "Skip", self.skip_groq, small=True).pack(side="right")
            about = ("Steward can now think with Groq, which is free and much faster. The key you have stays as the backup."
                     if can_skip else "This is the AI that does Steward's thinking. You only do this once.")
            if can_skip is None:
                about = "With more than one key, Groq thinks first and Gemini or Claude is the backup."
            self.label(page, about, 14, SOFT, wraplength=s(420), justify="left").pack(anchor="w", padx=s(16), pady=(0, s(10)))
            for name, info in BRAINS.items():
                chosen = name == self.brain
                row = tk.Frame(page, bg=PANEL if chosen else BG, highlightthickness=max(1, s(1)), takefocus=1, cursor="hand2",
                               highlightbackground=SILVER if chosen else LINE, highlightcolor=CREAM)
                row.pack(fill="x", padx=s(16), pady=s(4))
                title = info["title"] + (" (recommended)" if name == "groq" else "") + (", key saved" if has_key(name) else "")
                self.label(row, title, 15, weight="bold").pack(anchor="w", padx=s(14), pady=(s(9), 0))
                self.label(row, info["about"], 13, SOFT).pack(anchor="w", padx=s(14), pady=(0, s(9)))
                for part in (row, *row.winfo_children()):
                    part.bind("<Button-1>", lambda e, n=name: self.pick_brain(n))
                row.bind("<space>", lambda e, n=name: self.pick_brain(n))
                row.bind("<Return>", lambda e, n=name: self.pick_brain(n))
            info = BRAINS[self.brain]
            self.label(page, info["steps"], 14, INK, wraplength=s(420), justify="left").pack(anchor="w", padx=s(16), pady=(s(12), s(10)))
            Pill(page, self, f"Open the {info['title'].split()[0]} page", lambda: webbrowser.open(info["page"])).pack(
                anchor="w", padx=s(16))
            line = tk.Frame(page, bg=BG)
            line.pack(fill="x", padx=s(16), pady=(s(12), s(4)))
            Pill(line, self, "Save", self.save_brain, fill=CREAM, ink=DEEP).pack(side="right", padx=(s(8), 0))
            self.key_field = Field(line, self, "Paste your key here", self.save_brain, secret=True)
            self.key_field.pack(side="left", fill="x", expand=True)
            self.key_message = self.label(page, "", 13, CREAM, wraplength=s(420), justify="left")
            self.key_message.pack(anchor="w", padx=s(16))
            if saved_key(self.brain) and can_skip is None:
                Pill(page, self, f"Forget my {info['title'].split()[0]} key", self.forget_brain, small=True).pack(
                    anchor="w", padx=s(16), pady=s(6))
            self.page("brain")

        def pick_brain(self, name):
            self.brain = name
            self.open_brain(self.brain_skip)

        def save_brain(self):
            key = self.key_field.take()
            if not key and self.brain == "claude" and self.brain_skip is not None:
                self.brain_done()  # signed in with "ant auth login": no key needed
                return
            if len(key) < 20 or re.search(r"\s", key):
                self.key_message.configure(text="That doesn't look like a whole key. Copy it again and paste it here."
                                           if key else "Paste your key in the box first.")
                return
            try:
                save_key(self.brain, key)
            except OSError as e:
                self.key_message.configure(text=f"I couldn't save the key ({e}).")
                return
            self.brain_done()

        def forget_brain(self):
            try:
                (HERE / BRAINS[self.brain]["file"]).unlink(missing_ok=True)
            except OSError as e:
                self.key_message.configure(text=f"I couldn't remove the key ({e}).")
                return
            if any(has_key(b) for b in BRAINS):
                if self.brain == "groq":
                    GROQ_SKIPPED.write_text("skipped\n")  # don't ask for it again on the next start
                self.brain_done()
            else:
                self.open_brain(None)
                self.key_message.configure(text="Removed. Steward needs a key before he can think again.")

        def skip_groq(self):
            GROQ_SKIPPED.write_text("skipped\n")
            self.brain_done()

        def brain_done(self):
            self.page("talk")
            if self.brain_skip is None:
                self.restart_steward()  # so he uses it straight away
            else:
                self.behind.key_ready.set()

        # ---- what you do ----
        def send_typed(self):
            if self.fetching:
                self.send_after = True  # wait for the picture you just pasted
                return
            waking = self.now == "starting" and (HERE / "my_name.txt").exists()
            if not (self.ready or waking):
                return  # on the first start he has questions himself: what you typed stays in the box
            text, picture = self.field.take(), self.attached
            if not (text or picture):
                return
            shown, preview = shorten(text), None
            if picture:
                preview = picture["preview"]
                if not preview:
                    shown = f"{shown}\n[{picture['name']}]".strip()
                # The picture goes first, so quotes in your own text can't get mixed up with it.
                text = f'"{picture["path"]}" {text or "What is in this picture?"}'
                self.attach(None)
            self.last_you, self.stopping = None, False
            self.chat.add("you", shown, preview=preview)
            if self.ready:
                self.behind.send("typed", text=text)
            else:
                self.early.append(text)  # not awake yet: he gets it as soon as he is

        def paste(self):
            """Ctrl+V, or Paste in the menu: text goes in the box, a picture goes with your message."""
            try:
                text = self.clipboard_get()
                if not (WINDOWS or MAC):  # some Linux programs hand out a picture as a long row of numbers
                    kinds = self.clipboard_get(type="TARGETS")
                    text = "" if "image/" in kinds and not re.search(r"STRING|TEXT|text/", kinds) else text
            except tk.TclError:
                text = ""  # no text, so maybe a picture
            text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\0", "")
            # Copied picture files also come as text: their names.
            lines = text.strip().split("\n")
            file_names = all(re.search(r"\.(?:jpe?g|png|webp|gif|bmp|tiff?|heic)$", line, re.I) for line in lines)
            if text.strip() and not file_names:
                self.paste_text(text)
            else:
                self.fetch_picture(instead=text)

        def paste_text(self, text):
            if not self.field.paste(text):
                self.chat.add("note", f"That's more than I can take in one go, so I kept the first {LONGEST:,} letters.")

        def paste_anywhere(self, event):
            """Ctrl+V while you're not in the typing box."""
            if self.current_page == "talk" and event.widget is not self.field.entry:
                self.paste()

        def fetch_picture(self, *file, instead=""):
            """Get the copied picture, or this file, ready in the background. Then on_picture gets it."""
            if self.fetching:
                return
            self.fetching = True
            self.picture_button.set("Getting it...", enabled=self.picture_button.enabled)

            def work():
                answer = ready_picture(self.s(180), *file)
                self.events.put(("picture", {"answer": answer, "file": file, "instead": instead}))
            threading.Thread(target=work, daemon=True).start()

        def on_picture(self, answer, file, instead):
            self.fetching = False
            send, self.send_after = self.send_after, False
            if answer.get("log"):
                self.on_log(answer["log"])
            if file and not answer.get("path"):
                answer = {"path": file[0], "name": Path(file[0]).name}  # no preview, but he may still be able to read it
            if answer.get("path"):
                small = answer.get("preview")
                self.attach({"path": answer["path"], "name": answer["name"],
                             "preview": tk.PhotoImage(data=small) if small else None})
            else:
                self.attach(self.attached)
                if instead.strip():
                    self.paste_text(instead)
                else:
                    self.chat.add("note", answer["problem"])
                    return  # don't send half of what you meant
            if answer.get("note"):
                self.chat.add("note", answer["note"])
            if send:
                self.send_typed()

        def add_picture(self):
            if self.fetching:
                return
            if self.attached:
                self.attach(None)
                return
            path = filedialog.askopenfilename(parent=self, title="Choose a picture for Steward", filetypes=[
                ("Pictures", "*.png *.jpg *.jpeg *.webp *.gif *.bmp"), ("All files", "*")])
            if path:
                self.fetch_picture(str(Path(path)))

        def attach(self, picture):
            """picture is {"path", "name", "preview"}, or None to take it away."""
            self.attached = picture
            name = picture["name"] if picture else ""
            self.picture_button.set(f"Remove {name[:14]}{'...' if len(name) > 14 else ''}" if picture else "Add picture",
                                    enabled=self.picture_button.enabled)
            if picture and picture["preview"]:
                self.preview.small = picture["preview"].subsample(2)
                self.preview.configure(image=self.preview.small)
                self.preview.pack(side="bottom", anchor="w", padx=self.s(4), pady=(0, self.s(8)), before=self.asking)
            else:
                self.preview.pack_forget()
            self.field.entry.focus_set()

        def switch_mic(self):
            """Off also stops what he's doing. He says that it's off, or that he's glad to hear you again."""
            if time.time() - self.mic_switched < 0.5:
                return  # a double click counts as one
            self.mic, self.mic_switched = not self.mic, time.time()
            self.stopping = not self.mic
            self.behind.send("mic", on=self.mic)
            self.show_status()

        def switch_ding(self):
            self.behind.send("turn_sound", on=not self.ding)  # he answers with on_turn_sound

        def stop(self):
            """Esc, and Stop on the small panel: end what he's doing. The microphone stays as it is."""
            if self.ready:
                self.behind.send("stop")

        def answer(self, yes):
            self.behind.send("answer", question=self.question, yes=yes)
            self.chat.add("you", "Yes" if yes else "No")
            self.ask_with()

        def ask_with(self, *buttons):
            """Show big buttons above the typing box. With none, take them away."""
            asking = self.work_asking if self.working else self.asking
            for child in asking.winfo_children():
                child.destroy()
            if not buttons:
                tk.Frame(asking, bg=BG, height=1).pack()  # makes the empty row shrink again
            for i, (text, command) in enumerate(buttons):
                Pill(asking, self, text, command, fill=PANEL if i else CREAM, ink=INK if i else DEEP).pack(
                    side="left", padx=(0, self.s(8)), pady=(0, self.s(10)))

        def restart_steward(self):
            self.on_work_over()
            self.behind.stop()
            self.ready, self.question, self.has_mic, self.mic, self.stopping = False, 0, True, True, False
            self.ask_with()
            self.ding_button.pack_forget()
            self.on_timers([])
            self.events = queue.Queue()  # whatever the old one still says doesn't matter
            self.behind = Behind(self.events)
            self.behind.start()

        # ---- what Steward does ----
        def read_events(self):
            for _ in range(200):
                try:
                    kind, data = self.events.get_nowait()
                except queue.Empty:
                    break
                try:
                    getattr(self, "on_" + kind, lambda **d: None)(**data)
                except tk.TclError:
                    return  # the window is closing
            self.after(40, self.read_events)

        def show_status(self):
            looks = {  # text, colour of the glow, dots going round
                "starting": ("Starting", SILVER, True),
                "listening": ("Listening. Just ask." if self.mic else "Microphone off. Click the button to talk, or type.",
                              CREAM if self.mic else "#6f5a5c", False),
                "dictating": ("Go on. Say \u201cdone\u201d when you've finished.", CREAM, False),
                "thinking": ("Thinking", SILVER, True),
                "speaking": ("Speaking", "#ff8f8f", False),
                "question": ("Waiting for your answer", CREAM, False),
                "stopped": ("Not running", "#6f5a5c", False)}
            text, self.crest.colour, self.crest.busy = looks["question" if self.question and self.now != "speaking" else self.now]
            if self.now == "listening" and not self.has_mic and not self.question:
                text = "Type to me below."
            if self.stopping and self.now == "thinking":
                text = "Stopping"
            elif self.now in ("thinking", "speaking") and not self.question:
                text += ". Press Esc to stop me."
            if self.now == "starting":
                text, took = self.step_text, int(time.time() - self.started)
                if took >= 10 and self.current_page == "talk":  # so you can see he isn't stuck
                    text += f"\n{took // 60}:{took % 60:02} so far"
            self.status.configure(text=text)
            self.show_bar(self.step_part if self.now == "starting" else None)
            if self.has_mic:
                self.mic_button.set(*(("Mic on", CREAM, DEEP) if self.mic else ("Mic off", RED, INK)), enabled=self.ready)
            else:
                self.mic_button.set("No microphone", PANEL, INK, enabled=False)
            for button in (self.send_button, self.picture_button):
                if button.enabled != self.ready:
                    button.set(button.text, enabled=self.ready)
            can_change = self.ready or self.now == "stopped"  # not halfway through starting
            if self.brain_button.enabled != can_change:
                self.brain_button.set("Brain", enabled=can_change)

        step_text, step_part, started, second_job = "Starting", None, time.time(), None

        def on_step(self, text, part=None):
            """part is how much of this step is done, from 0 to 1. None when there's no telling."""
            if self.now != "starting" or self.step_text == "Starting":
                self.started = time.time()
            self.now, self.step_text, self.step_part = "starting", text + "...", part
            self.show_status()
            if not self.second_job:
                self.second_job = self.after(1000, self.each_second)

        def each_second(self):
            self.second_job = None
            if self.now == "starting":
                self.show_status()
                self.second_job = self.after(1000, self.each_second)

        def show_bar(self, part):
            if part is None:
                self.bar.pack_forget()
                return
            self.bar.delete("all")
            width, y, thick = self.s(240), self.s(5), self.s(6)
            for end, colour in ((1, LINE), (part, CREAM)):
                if end > 0:
                    self.bar.create_line(y, y, y + (width - 2 * y) * end, y, fill=colour, width=thick, capstyle="round")
            self.bar.pack(after=self.status, pady=(0, self.s(8)))

        def on_first_time(self):
            self.chat.add("note", "First start: I'm getting my parts from the internet. It usually takes a minute or two, just once.")

        def on_need_key(self, can_skip):
            self.now, self.step_text, self.step_part = "starting", "Waiting for a key", None
            self.show_status()
            self.brain = "groq"
            self.open_brain(can_skip)
            self.show_yourself()

        def on_ready(self):
            self.ready = True
            self.behind.send("put_away", on=self.put_away)
            self.show_status()
            if self.current_page == "talk" and not self.field.focused:
                self.field.entry.focus_set()
            for text in self.early:
                self.behind.send("typed", text=text)
            self.early = []
            if WINDOWS and not self.watching_hotkey:  # not earlier: the shortcut goes first
                self.watching_hotkey = True
                threading.Thread(target=watch_hotkey, args=(lambda: self.events.put(("key", {})),), daemon=True).start()

        def on_status(self, now):
            if self.ready and (now != self.now or self.stopping):
                self.now = now
                if now == "listening":
                    self.stopping = False  # he's done with what you stopped
                self.show_status()

        ding = True

        def on_turn_sound(self, on):
            """The ding for "your turn" is on or off. He only says so when he has a microphone and speakers."""
            self.ding = on
            self.ding_button.set("Ding on" if on else "Ding off")
            self.ding_button.pack(side="left")

        def on_timers(self, running):
            """Steward's timers changed. Each has a label and "ends", a time.time()."""
            self.running = running
            self.show_timers()

        running, clock_job = (), None

        def show_timers(self):
            if self.clock_job:
                self.after_cancel(self.clock_job)
                self.clock_job = None
            texts = []
            for timer in self.running:
                left = max(0, math.ceil(timer["ends"] - time.time()))
                clock = f"{left // 3600}:{left % 3600 // 60:02}:{left % 60:02}" if left >= 3600 else f"{left // 60}:{left % 60:02}"
                texts.append(clock + (f"  {timer['label']}" if timer.get("label") else ""))
            self.title(f"{texts[0]} - Steward" if texts else "Steward")
            if texts:
                self.clocks.configure(text="\n".join(texts), font=self.font(24 if len(texts) == 1 else 17, "bold"))
                self.clocks.pack(after=self.status, pady=(0, self.s(8)))
                self.clock_job = self.after(250, self.show_timers)
            else:
                self.clocks.pack_forget()

        def on_level(self, value):
            self.crest.target = max(self.crest.target, value)

        def on_said(self, text, name="Steward"):
            if name != self.name["text"]:  # you can give him another name
                self.name.configure(text=name if len(name) < 14 else name[:12] + "...")
                self.crest.itemconfigure(self.crest.letter, text=name[:1].upper())
            self.chat.add("said", text)

        def on_you(self, text):
            self.last_you = self.chat.add("you", text)

        def on_note(self, text, copy=None):
            self.chat.add("note", text, ("Copy the folder's address", copy) if copy else None)

        def on_history(self, last=False):
            """You said "show me my chat history", or "open my last chat"."""
            if last:
                self.open_last_chat()
            else:
                self.page("history")
            self.show_yourself()

        def on_history_deleted(self, current=True, problem=""):
            """Chats are gone. current: the one that's going on now too."""
            if problem:
                messagebox.showerror("Steward", f"I couldn't delete that ({problem}).", parent=self)
                return
            if current:
                self.chat.clear()
                self.last_you = None
            place = self.history_box.yview()[0] if self.reading is None else 0  # stay where you were in the list
            self.fill_history()
            self.history_box.yview_moveto(place)

        def on_no_microphone(self):
            self.has_mic = False
            self.chat.add("note", "I couldn't use a microphone, so please type to me. Plugged one in? Close me and start me again."
                          + (" On Linux, this may help: sudo apt install libportaudio2" if not (WINDOWS or MAC) else ""))

        def on_question(self, number, text):
            self.question = number
            self.ask_with(("Yes", lambda: self.answer(True)), ("No", lambda: self.answer(False)))
            self.was_minimized = "" if self.is_open() else self.state()
            if self.was_minimized:
                self.open_up()
                self.lift()
            self.page("talk")
            self.show_status()
            if self.working:
                self.show_work(text)

        def on_question_over(self):
            self.question = 0
            self.ask_with()
            if self.working:
                self.show_work(self.working["step"])
            self.close_again(self.was_minimized)
            self.was_minimized = ""
            self.show_status()

        def on_log(self, text):
            text = text.rstrip()
            self.log.append(text)
            del self.log[:-3000]
            if self.current_page == "details":
                self.fill_log(text + "\n")
            line = text.strip()
            if line.startswith("[ears] Not answered") and self.last_you:
                self.last_you["faint"] = True  # heard, but it didn't seem meant for him
                self.last_you = None
                self.chat.draw_all()
                self.chat.add("note", line.removeprefix("[ears] "))
            elif line.startswith(("[ears] Noted:", "[ears] The microphone was silent", "[tip] No need")):
                self.chat.add("note", line.split("] ", 1)[1])
            elif line.startswith("[ears] Loading Whisper") and not self.ready:
                self.on_step("Getting my ears ready. The first time takes a few minutes")
            elif line.startswith("[ears] Measuring") and not self.ready:
                self.on_step("Listening to the room. Please stay quiet for a second")

        # ---- while he uses the mouse ----
        # The window becomes a small panel that stays on top, in a corner. It doesn't show in his pictures of
        # the screen, and it jumps to another corner when he has to click where it is.
        def on_working(self, step, ends=None):
            """He's working on the screen. ends = when he thinks he'll be done, a time.time()."""
            if not self.working:
                was = self.state()
                if was != "normal":
                    self.deiconify()
                    self.state("normal")
                self.update_idletasks()
                self.working = {"was": was, "place": self.geometry(), "page": self.current_page, "corner": 0, "tall": 0}
                self.minsize(1, 1)
                self.attributes("-topmost", True)
                self.place_icon()
                was_typing = self.has_keyboard(self.field.entry) and not self.field.showing_hint
                self.page("work")
                self.ask_with()
                unsent = self.field.take()  # you were halfway through a message: go on with it here
                if unsent:
                    self.work_field.fill(unsent)
                    if was_typing:
                        self.work_field.entry.focus_set()
                        self.panel_used()
                self.count_down()
            self.working["step"], self.working["ends"] = step, ends
            if not self.question:
                self.show_work(step)

        def on_work_over(self):
            self.on_photo(False)
            if not self.working:
                return
            typing, unsent = self.typing_in_panel(), self.work_field.take()
            before, self.working = self.working, None
            for child in self.work_asking.winfo_children():
                child.destroy()
            self.leave_out(False)
            self.hidden = False
            self.attributes("-topmost", False)
            self.page(before["page"])
            self.minsize(self.s(400), self.s(520))
            self.geometry(before["place"])
            if unsent:
                self.field.fill(unsent)
                self.field.redraw()
            if typing:
                self.field.entry.focus_set()  # you can just go on typing
                if self.put_away:
                    self.show_yourself()
            elif before["was"] == "iconic" or self.put_away:
                self.update_idletasks()  # get its size back first
                self.close_again(before["was"])
            self.place_icon()

        def has_keyboard(self, widget):
            try:
                return self.focus_displayof() is widget
            except KeyError:
                return True  # one of the little right-click menus is open

        def panel_used(self, event=None):
            if event and event.type == tk.EventType.FocusIn:
                self.panel_since = time.time()
            elif event and event.type == tk.EventType.Key and time.time() - self.panel_since < 0.15:
                return "break"  # nobody types that soon: it's the last letter he was typing somewhere else
            self.used_panel = time.time()

        def typing_in_panel(self):
            """Are you typing in the panel? He waits while you are, so his keys can't land in your message.
            If you walk away from it, he goes on after a while. What you typed stays there."""
            if not self.working or not self.has_keyboard(self.work_field.entry):
                return False
            return time.time() - self.used_panel < (20 if self.work_field.content() else 6)

        def send_from_panel(self):
            text = self.work_field.take()
            if not text:
                return
            self.used_panel = 0.0  # he can go on
            self.last_you = None
            self.chat.add("you", shorten(text))
            self.behind.send("typed", text=text)

        def on_told(self, later):
            """He got what you typed during the job."""
            if self.working and not self.question:
                self.show_work("I'll get to that when I'm done." if later else "Understood.")

        def on_busy(self, number):
            """He asks if you're using the panel: typing in it, or with the mouse on it."""
            x, y = self.winfo_pointerxy()
            left, top, wide, tall = self.winfo_x(), self.winfo_y(), *self.corners()[0][2:]
            self.behind.send("reply", number=number, window=self.handle(), typing=self.typing_in_panel(),
                             over=bool(self.working) and left <= x <= left + wide and top <= y <= top + tall)

        def show_work(self, text):
            """Put this line on the panel, and make the panel fit it."""
            self.work_step.configure(text=text if self.question or len(text) < 90 else text[:87] + "...")
            self.update_idletasks()
            tall = self.pages["work"].winfo_reqheight()
            if tall != self.working["tall"]:
                self.working["tall"] = tall
                self.to_corner()

        def corners(self):
            """Where the panel can be: (x, y, width, height) with its title bar, the nicest place first."""
            side = self.winfo_rootx() - self.winfo_x()
            wide, tall = self.s(360) + 2 * side, self.working["tall"] + self.winfo_rooty() - self.winfo_y() + side
            gap, taskbar = self.s(12), self.s(60)
            left, right = gap, self.winfo_screenwidth() - wide - gap
            top, bottom = self.s(40), self.winfo_screenheight() - tall - taskbar
            return [(x, y, wide, tall) for x, y in ((right, bottom), (left, bottom), (right, top), (left, top))]

        def to_corner(self):
            x, y, _, _ = self.corners()[self.working["corner"]]
            self.geometry(f"{self.s(360)}x{self.working['tall']}+{x}+{y}")

        def count_down(self):
            if not self.working:
                return
            left = None if self.working.get("ends") is None else math.ceil(self.working["ends"] - time.time())
            self.time_left.configure(text="Waiting for your answer" if self.question else
                                     "Waiting while you type" if self.typing_in_panel() else
                                     "Working out how long" if left is None else
                                     f"About {left // 60}:{left % 60:02} left" if left > 0 else "Nearly finished")
            self.after(250, self.count_down)

        def on_make_room(self, number, spots):
            """He's about to use the mouse or keyboard at these spots: be somewhere else."""
            def clear_of(place):
                x, y, wide, tall = place
                near = self.s(10)
                return not any(x - near <= sx <= x + wide + near and y - near <= sy <= y + tall + near for sx, sy in spots)
            clear, wait, typing = True, 1, self.typing_in_panel()
            if self.working and not typing:  # it mustn't jump away while you type in it
                places = self.corners()
                here = (self.winfo_x(), self.winfo_y(), *places[0][2:])
                if not clear_of(here):
                    free = [i for i, place in enumerate(places) if clear_of(place)]
                    clear, wait = bool(free), 150
                    if free:
                        self.working["corner"] = free[0]
                        self.to_corner()
            self.after(wait, lambda: self.behind.send("reply", number=number, clear=clear, window=self.handle(), typing=typing,
                                                      keyboard=not self.has_keyboard(None)))

        def on_hand_over(self, number, to):
            """Windows: give the keyboard to this window, so what he types lands there."""
            def give():  # in a thread, because Windows talks to this window meanwhile
                if to:
                    import ctypes
                    ctypes.windll.user32.SetForegroundWindow(ctypes.c_void_p(to))
                self.events.put(("handed_over", {"number": number}))
            threading.Thread(target=give, daemon=True).start()

        def on_handed_over(self, number):
            self.behind.send("reply", number=number, window=self.handle())

        def on_photo(self, on, number=None):
            """He takes a picture of the screen: don't be in it. Newer Windows can leave a window out of
            pictures while you still see it. Elsewhere it's see-through for a moment."""
            wait = 1
            if self.hidden == "closed" and (not on or self.is_open()):
                self.hidden = False
            if on and not self.hidden and not self.is_open():
                self.hidden = "closed"  # only the icon has to go. Windows would bring a closed window back half-drawn
                wait = 150
            elif on and not self.hidden:
                self.hidden = "left out" if self.leave_out(True) else "see-through"
                if self.hidden == "see-through":
                    self.attributes("-alpha", 0.0)
                wait = 150  # until it's off the screen
            elif not on and self.hidden == "see-through":
                self.attributes("-alpha", 1.0)
                self.hidden = False
            elif not on and self.hidden and not self.working:  # during a job it can stay left out
                self.leave_out(False)
                self.hidden = False
            self.place_icon()
            if number is not None:
                self.after(wait, lambda: self.behind.send("reply", number=number))

        def leave_out(self, on):
            if not WINDOWS:
                return False
            import ctypes
            return bool(ctypes.windll.user32.SetWindowDisplayAffinity(ctypes.c_void_p(self.handle()), 0x11 if on else 0))

        def handle(self):
            """Windows' number for this window."""
            if not WINDOWS:
                return None
            import ctypes
            return ctypes.windll.user32.GetParent(self.winfo_id())

        def on_failed(self, text):
            self.on_work_over()
            self.on_timers([])
            self.ready, self.question, self.now = False, 0, "stopped"
            self.page("talk")
            self.chat.add("note", text + " Press Try again. If it keeps happening, the reason is in Details.")
            self.ask_with(("Try again", self.restart_steward), ("Details", lambda: self.page("details")))
            self.show_status()
            self.show_yourself()

        def on_goodbye(self):
            self.close()

        def on_restart(self):
            """The window itself was updated: open the new one and close this one."""
            self.lock.close()
            subprocess.Popen([sys.executable, str(HERE / "app.py")], cwd=HERE, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.close()

        # ---- opening and closing the window ----
        # Closed with Ctrl+Shift+G or the icon, only the icon is left. He goes on listening, but only for his name.
        def on_key(self):
            """You pressed Ctrl+Shift+G."""
            if time.time() - self.key_used > 0.4:  # holding the keys down counts as once
                self.open_or_close()
            self.key_used = time.time()

        def open_or_close(self, front=False):
            """front: the window was in front until you clicked the icon."""
            if (front or self.in_front()) and self.is_open() and not self.working:
                self.close_up()
            else:
                self.on_show()  # also when it's open but behind something else

        def is_open(self):
            return self.state() not in ("withdrawn", "iconic")

        def in_front(self):
            if not self.is_open():
                return False
            if WINDOWS:
                return foreground() == self.handle()
            return not self.has_keyboard(None)

        def close_up(self):
            if self.working:
                return  # the small panel shows what he's doing with your mouse
            if not self.icon:
                self.iconify()  # without the icon he'd be nowhere to be seen
                return
            self.was_full = self.state() == "zoomed"
            self.put_away = True
            self.withdraw()
            self.icon.after(30, self.icon.give_back)
            self.place_icon()  # the screen may have changed
            self.behind.send("put_away", on=True)

        def open_up(self):
            self.deiconify()
            if self.was_full:
                self.state("zoomed")
                self.was_full = False

        def close_again(self, was):
            """was: how the window was before he had to show it himself, "withdrawn", "iconic" or "" for open."""
            if was == "withdrawn" and self.put_away:
                self.was_full = self.was_full or self.state() == "zoomed"
                self.withdraw()
            elif was == "iconic":
                self.iconify()

        def place_icon(self):
            if self.icon:
                self.icon.place_it()

        def on_show(self):
            """You opened him with Ctrl+Shift+G, the icon or the shortcut: get ready for a question."""
            if self.working:
                self.show_yourself()  # he waits while you type in the panel
                self.work_field.entry.focus_force()
                self.panel_used()
                return
            self.show_yourself()
            if self.ready:
                self.page("talk")
                self.behind.send("called")
            if self.current_page == "talk":
                self.field.entry.focus_force()

        def show_yourself(self):
            if self.state() != "zoomed":  # this would make a full-size window small
                self.open_up()
            self.was_minimized = ""
            if self.put_away:
                self.put_away = False
                self.behind.send("put_away", on=False)
            self.lift()
            self.focus_force()

        def close(self):
            self.withdraw()
            if self.icon:
                self.icon.withdraw()
            self.behind.stop()
            self.destroy()

    return Window


# ================================================================ STARTING ===

def only_one(events):
    """Make sure there's one Steward. Returns the lock to hold on to, or None if he's already open
    (then his window is brought to the front, or closed if Ctrl+Shift+G was pressed while it was there)."""
    lock = socket.socket()
    if WINDOWS:
        lock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    else:
        lock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    for _ in range(10):
        try:
            lock.bind(("127.0.0.1", PORT))
            break
        except OSError:
            try:
                if WINDOWS:  # let the window that's already open come to the front
                    import ctypes
                    ctypes.windll.user32.AllowSetForegroundWindow(-1)
                with socket.create_connection(("127.0.0.1", PORT), timeout=1) as other:
                    if other.recv(20) == b"steward":
                        if "--key" in sys.argv:
                            other.sendall(b"key")
                        return None
            except OSError:
                pass
            time.sleep(0.3)  # the old window may still be closing after an update
    else:
        return lock  # another program uses this number: better two Stewards than none
    lock.listen()

    def wait_for_others():
        while True:
            try:
                other, _ = lock.accept()
            except OSError:
                return  # closed
            with other:
                try:
                    other.sendall(b"steward")
                except OSError:
                    continue
                try:
                    other.settimeout(1)
                    key = other.recv(20) == b"key"
                except OSError:
                    key = False
            events["now"]().put(("key" if key else "show", {}))
    threading.Thread(target=wait_for_others, daemon=True).start()
    return lock


def launch() -> int:
    """Open the window on its own, so the start file can close. Returns 1 if this Python can't
    show windows; the start file then runs Steward in the terminal."""
    try:
        import tkinter
        tkinter.Tk().destroy()
    except Exception as e:
        print(f"This Python can't open windows ({e}), so Steward runs here instead.")
        return 1
    python = Path(sys.executable)
    if WINDOWS and python.with_name("pythonw.exe").exists():
        python = python.with_name("pythonw.exe")  # the Python without a black window
    more = {"creationflags": subprocess.DETACHED_PROCESS} if WINDOWS else {"start_new_session": True}
    subprocess.Popen([str(python), str(HERE / "app.py")], cwd=HERE, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **more)
    return 0


def main() -> int:
    if "--launch" in sys.argv:
        return launch()
    if WINDOWS:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)  # sharp on zoomed screens
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Steward.App")  # his own taskbar icon
        except Exception:
            pass
    events = queue.Queue()
    holder = {"now": lambda: events}
    lock = only_one(holder)
    if lock is None:
        return 0
    window = make_window_class()(events)
    window.lock = lock
    holder["now"] = lambda: window.events
    window.mainloop()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        (HERE / "window_error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        if WINDOWS:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, "Steward's window couldn't open. The reason is in window_error.txt, "
                                                   "in Steward's app folder.", "Steward", 0x10)
        raise
