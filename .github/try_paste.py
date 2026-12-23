"""Temporary test: real clipboard, real window, pretend Steward."""
import base64, io, os, queue, subprocess, sys, time, threading
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import app
from PIL import Image, ImageDraw, ImageGrab
MAC, WIN = sys.platform == "darwin", os.name == "nt"
tmp = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "Steward test"; tmp.mkdir(exist_ok=True)
pic = tmp / "cat photo.png"
im = Image.new("RGB", (900, 600), "#3a7ca5"); ImageDraw.Draw(im).ellipse((250, 100, 650, 500), fill="#f4d35e"); im.save(pic)
sent = []
class Fake:
    def __init__(self, events): pass
    def start(self): pass
    def stop(self): pass
    def send(self, kind, **d): sent.append((kind, d))
app.Behind = Fake
app.watch_hotkey = lambda f: None
def ps(c): subprocess.run(["powershell", "-STA", "-NoProfile", "-Command", c], check=True)
def copy_image():
    if WIN: ps(f"Add-Type -A System.Windows.Forms,System.Drawing; [Windows.Forms.Clipboard]::SetDataObject([Drawing.Image]::FromFile('{pic}'),$true)")
    elif MAC: subprocess.run(["osascript", "-e", f'set the clipboard to (read (POSIX file "{pic}") as «class PNGf»)'], check=True)
    else: subprocess.run(["xclip", "-selection", "clipboard", "-t", "image/png", "-i", str(pic)], check=True, stdout=-3, stderr=-3)
def copy_file():
    if WIN: ps(f"Set-Clipboard -LiteralPath '{pic}'")
    elif MAC: subprocess.run(["osascript", "-e", f'tell application "Finder" to set the clipboard to (POSIX file "{pic}")'], check=True)
w = app.make_window_class()(queue.Queue())
class L:  close = lambda s: None
w.lock = L()
def pump(sec=0.4, until=lambda: False):
    end = time.time() + sec
    while time.time() < end and not until(): w.update(); time.sleep(.01)
def shot(name):
    pump(.5)
    try:
        w.lift(); pump(.2)
        x, y = w.winfo_rootx(), w.winfo_rooty()
        i = ImageGrab.grab(bbox=(x, y, x + w.winfo_width(), y + w.winfo_height())).convert("RGB")
        i.save(tmp / f"{name}.png"); i.thumbnail((700, 700)); b = io.BytesIO(); i.save(b, "JPEG", quality=60)
        if os.environ.get("CI"): print(f"SHOT {name} " + base64.b64encode(b.getvalue()).decode())
    except Exception as e: print("no shot", e)
bad = []
def check(what, ok, more=""):
    print("ok  " if ok else "FAIL", what, "" if ok else more); ok or bad.append(what)
entry = w.field.entry
key = "<Command-v>" if MAC else "<Control-v>"
def ctrl_v(): entry.focus_force(); pump(.1); entry.event_generate(key); pump(.2)
w.on_said("Good evening, Master Wayne. Just ask me anything."); w.on_ready(); w.on_status("listening"); pump()
# text
three = 'Dear Bruce,\nthe gala is "on" Friday.\nGoodbye'
w.copy(three); w.update(); ctrl_v()
check("three lines pasted", w.field.content() == three, repr(w.field.content()))
check("box grew to 3", w.field.lines == 3, w.field.lines)
entry.insert("1.0", "Make this shorter:\n"); shot("text")
entry.event_generate("<Return>"); pump()
check("sent whole", sent[-1] == ("typed", {"text": "Make this shorter:\n" + three}), sent[-1:])
check("box small again", w.field.lines == 1 and w.field.content() == "", (w.field.lines, w.field.content()))
entry.insert("end", "a"); entry.event_generate("<Shift-Return>"); pump(.1)
check("shift+enter = new line", w.field.content() == "a\n", repr(w.field.content())); w.field.take()
w.copy("word " * 5000); w.update(); ctrl_v()
check("cut at the limit", len(w.field.content()) == app.LONGEST, len(w.field.content()))
check("said so", "kept the first" in w.chat.messages[-1]["text"]); w.send_typed(); pump()
check("bubble shortened", len(w.chat.messages[-1]["text"]) < 800)
# pictures
n = len(sent); copy_image(); w.update(); t = time.time(); ctrl_v()
entry.insert("end", 'What is 5" here?'); entry.event_generate("<Return>")  # Enter before the picture is in
check("waits for the picture", len(sent) == n or not w.fetching)
pump(30, lambda: len(sent) > n); print("picture took %.1fs" % (time.time() - t))
check("picture sent", len(sent) > n, w.chat.messages[-1]["text"])
if len(sent) > n:
    import vision
    found = vision.find_picture_in(sent[-1][1]["text"]); print(sent[-1])
    check("he finds picture and question", found and found[1] == 'What is 5" here?', found)
    check("right pixels", found and Image.open(found[0]).size == (900, 600) and Image.open(found[0]).getpixel((450, 300))[0] > 200)
copy_image(); w.update(); ctrl_v(); pump(30, lambda: not w.fetching)
check("preview waiting", bool(w.attached and w.attached["preview"])); shot("picture")
w.add_picture(); check("removed", w.attached is None)
if WIN or MAC:
    copy_file(); w.update(); ctrl_v(); pump(30, lambda: not w.fetching)
    check("copied file", w.attached and w.attached["name"] == "cat photo.png" and Path(w.attached["path"]).samefile(pic), w.attached or w.chat.messages[-1]["text"])
    w.attach(None)
w.fetch_picture(str(pic)); pump(30, lambda: not w.fetching)
check("chosen file has preview", w.attached and w.attached["preview"]); w.attach(None)
if WIN: ps("Set-Clipboard -Value $null")
elif MAC: subprocess.run(["osascript", "-e", 'set the clipboard to ""'])
else: w.clipboard_clear(); w.update()
ctrl_v(); pump(30, lambda: not w.fetching)
print("empty clipboard says:", w.chat.messages[-1]["text"]); shot("end")
check("no crash with empty clipboard", w.attached is None)
# while waking up
(app.HERE / "my_name.txt").write_text("Bruce")
w.ready, w.now = False, "starting"; entry.insert("end", "early"); w.send_typed(); check("early kept", w.early == ["early"], w.early); w.on_ready(); check("early sent", sent[-1][1].get("text") == "early")
(app.HERE / "my_name.txt").unlink()
# the key box
w.open_brain(); pump(.2); w.copy("gsk_" + "x" * 30); w.key_field.entry.focus_force(); pump(.2); w.key_field.entry.event_generate(key); pump(.2)
check("key box still pastes", w.key_field.content() == "gsk_" + "x" * 30, w.key_field.content())
check("key hidden", w.key_field.entry.cget("show") == "\u2022")
print("FAILED:" if bad else "ALL GOOD", bad); sys.stdout.flush(); w.close(); os._exit(bool(bad))
