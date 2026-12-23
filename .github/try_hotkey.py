import ctypes, io, os, pathlib, subprocess, sys, time, zipfile
from ctypes import wintypes
import pyautogui, psutil
pyautogui.FAILSAFE = False
u = ctypes.windll.user32; u.GetForegroundWindow.restype = wintypes.HWND
ROOT = pathlib.Path.cwd(); W = pathlib.Path.home() / "try it"
def fg():
    h = u.GetForegroundWindow(); k = ctypes.create_unicode_buffer(99); u.GetClassNameW(wintypes.HWND(h), k, 99); t = ctypes.create_unicode_buffer(99); u.GetWindowTextW(wintypes.HWND(h), t, 99); return k.value, t.value
def procs(): return [p for p in psutil.process_iter(["cmdline"]) if any(x in " ".join(p.info["cmdline"] or []) for x in ("app.py", "steward.py"))]
def press(label, want=15):
    pyautogui.hotkey("ctrl", "shift", "g"); t = time.time()
    while time.time() - t < want:
        if fg()[0] == "TkTopLevel": print(f"RESULT {label}: in front after {time.time()-t:.2f}s", flush=True); return True
        time.sleep(.03)
    print(f"RESULT {label}: FAILED, front is {fg()}", flush=True); return False
def ready():
    log = d / "app/fake_log.txt"
    for _ in range(300):
        if log.exists() and "ready" in log.read_text(): return
        time.sleep(1)
    print("NOT READY")
def other():
    subprocess.Popen(["notepad"]); time.sleep(3); pyautogui.click(400, 400); time.sleep(.5); print("other program in front:", fg())
zipfile.ZipFile(io.BytesIO((ROOT / "docs/download/Steward-Windows.zip").read_bytes())).extractall(W); d = W / "Steward"; a = d / "app"
(a / "groq_key.txt").write_text("gsk_" + "a" * 30); (a / "my_name.txt").write_text("Bruce"); (a / "his_name.txt").write_text("Steward")
b = a / "brain.py"; b.write_text(b.read_text(encoding="utf-8") + '''
import pathlib as _p
def _log(t): open(_p.Path(__file__).with_name("fake_log.txt"),"a").write(t+chr(10))
class FAKE:
    name="Fake"
    def reset(self): pass
    def think(self,cmd): _log("asked: "+cmd); return "You said: "+cmd
def make_brain(): _log("ready"); return FAKE()
''', encoding="utf-8")
# an old v3 shortcut without a key combo, like the user has
lnk = pathlib.Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Steward.lnk"
subprocess.run(["powershell", "-Command", f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{lnk}');$s.TargetPath='C:\\Windows\\notepad.exe';$s.Save()"])
(a / "shortcut_made.txt").write_text("made v3\n"); time.sleep(3)
print("explorer:", [p.pid for p in psutil.process_iter(["name"]) if p.info["name"] == "explorer.exe"])
subprocess.Popen(["cmd", "/c", str(d / "Start Steward (Windows).bat")], cwd=d, creationflags=subprocess.CREATE_NEW_CONSOLE)
ready(); time.sleep(12); print("marker", (a / "shortcut_made.txt").read_text(), "front", fg())
print(subprocess.run(["powershell", "-Command", f"(New-Object -ComObject WScript.Shell).CreateShortcut('{lnk}').Hotkey"], capture_output=True, text=True).stdout)
other(); press("behind another program"); time.sleep(1)
pyautogui.write("cute cats", interval=.03); pyautogui.press("enter"); time.sleep(4)
print("LOG", (a / "fake_log.txt").read_text())
h = u.FindWindowW("TkTopLevel", None); u.ShowWindow(wintypes.HWND(h), 6); time.sleep(1); press("minimized"); time.sleep(1)
(a / "fake_log.txt").unlink()
u.PostMessageW(wintypes.HWND(u.FindWindowW("TkTopLevel", None)), 0x10, 0, 0); time.sleep(5); print("closed, left over:", len(procs())); print("front", fg())
if press("closed", 20):
    time.sleep(.7); pyautogui.write("cute dogs", interval=.03); pyautogui.press("enter"); ready(); time.sleep(12)
    print("LOG", (a / "fake_log.txt").read_text() if (a / "fake_log.txt").exists() else None)
for p in procs(): p.kill()
time.sleep(2); n = len(procs())
# no shortcut any more: the window itself looks after the key
lnk.unlink(); time.sleep(3); (a / "fake_log.txt").unlink(missing_ok=True)
subprocess.Popen([str(a / ".venv/Scripts/pythonw.exe"), str(a / "app.py")], cwd=a); ready(); time.sleep(10); other(); press("shortcut deleted")
print("window error:", (a / "window_error.txt").exists())
for p in procs(): p.kill()
