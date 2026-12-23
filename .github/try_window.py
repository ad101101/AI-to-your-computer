import base64, io, os, pathlib, platform, shutil, subprocess, sys, threading, time, zipfile, http.server, functools
import pyautogui
from PIL import Image
pyautogui.FAILSAFE = False
SYS = {"Windows": "Windows", "Darwin": "Mac"}[platform.system()]
ROOT, WORK = pathlib.Path.cwd(), pathlib.Path.home() / "try it" ; WORK.mkdir(exist_ok=True)
SHOTS = ROOT / "shots"; SHOTS.mkdir(exist_ok=True)
START = {"Windows": "Start Steward (Windows).bat", "Mac": "Start Steward (Mac).command"}[SYS]
FAKE = '''
class FAKE:
    name="Fake"
    def reset(self): pass
    def think(self,cmd):
        import time,safety,pathlib,tools
        log=lambda t: open(pathlib.Path(__file__).with_name("fake_log.txt"),"a").write(t+chr(10))
        log("asked: "+cmd); time.sleep(1)
        if "delete" in cmd:
            ok=safety.confirm("Shall I delete notes.txt, sir?","delete","notes.txt"); log("confirm: "+str(ok)); return "Deleted, sir." if ok else "I left it alone, sir."
        if "playing" in cmd or "apps" in cmd:
            t=time.time(); r=tools.run_tool("now_playing",{}); log("now_playing %.1fs %r"%(time.time()-t,r))
        return "You said: "+cmd
def make_brain(): return FAKE()
'''
def shot(name):
    p = SHOTS / f"{SYS}-{name}.png"
    if SYS == "Mac": subprocess.run(["screencapture", "-x", str(p)])
    else: pyautogui.screenshot(str(p))
    im = Image.open(p).convert("RGB"); im.thumbnail((1400, 1000)); im.save(p.with_suffix(".jpg"), quality=55)
    b = base64.b64encode(p.with_suffix(".jpg").read_bytes()).decode()
    for i in range(0, len(b), 6000): print(f"IMG {p.stem} {b[i:i+6000]}")
def windows():
    if SYS == "Mac": return []
    import ctypes; from ctypes import wintypes; out = []; u = ctypes.windll.user32
    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def f(h, _):
        k, t = ctypes.create_unicode_buffer(64), ctypes.create_unicode_buffer(200); r = wintypes.RECT()
        u.GetClassNameW(wintypes.HWND(h), k, 64); u.GetWindowTextW(wintypes.HWND(h), t, 200); u.GetWindowRect(wintypes.HWND(h), ctypes.byref(r))
        if u.IsWindowVisible(wintypes.HWND(h)) and t.value: out.append((k.value, t.value, (r.left, r.top, r.right, r.bottom)))
        return True
    u.EnumWindows(f, 0); return out
def procs():
    for _ in range(5):
        try: return procs_once()
        except OSError as e: print('psutil', e); time.sleep(1)
    return []
def procs_once():
    import psutil
    r = []
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        c = " ".join(p.info["cmdline"] or [])
        if ("app.py" in c or "steward.py" in c or "Steward" in c) and p.pid != os.getpid() and "try_window" not in c: r.append((p.pid, p.info["name"], c[:160]))
    return r
def ready(app, seconds):
    end = time.time() + seconds
    while time.time() < end:
        if any("steward.py" in c for _, _, c in procs()): time.sleep(30); return True
        time.sleep(1)
    print("NOT READY"); return False
def start(folder):
    print("START", folder)
    if SYS == "Windows": subprocess.Popen(["cmd", "/c", str(folder / START)], cwd=folder, creationflags=subprocess.CREATE_NEW_CONSOLE)
    else: subprocess.run(["bash", START], cwd=folder)
def prepare(zip_bytes, name):
    d = WORK / name; zipfile.ZipFile(io.BytesIO(zip_bytes)).extractall(d); d = d / "Steward"
    if SYS == "Mac": os.chmod(d / START, 0o755)
    (d / "app/groq_key.txt").write_text("gsk_" + "a" * 30); (d / "app/my_name.txt").write_text("Bruce")
    return d
def kill():
    import psutil
    for pid, *_ in procs():
        try: psutil.Process(pid).kill()
        except psutil.Error: pass
    time.sleep(2)
def talk(app):
    shot("ready" + app.parent.parent.name)
    ws = [w for w in windows() if w[0] == "TkTopLevel"]
    print("windows", windows())
    if ws:
        l, t, r, b = ws[0][2]; pyautogui.click(l + 150, b - 80)
    for text in ("what is playing, and apps", "delete my notes"):
        pyautogui.write(text, interval=0.03); pyautogui.press("enter"); time.sleep(12)
    shot("question" + app.parent.parent.name)
    pyautogui.write("yes"); pyautogui.press("enter"); time.sleep(5); shot("answered" + app.parent.parent.name)
    f = app / "fake_log.txt"; 
    if ws: pyautogui.click(r - 50, t + 60); time.sleep(2); shot("details" + app.parent.parent.name)
    print("LOG", f.read_text() if f.exists() else None); print("procs", procs())

new = (ROOT / f"docs/download/Steward-{SYS}.zip").read_bytes()
old = subprocess.run(["git", "show", f"origin/main:docs/download/Steward-{SYS}.zip"], capture_output=True).stdout
if "fresh" in sys.argv:
    d = prepare(new, "fresh"); b = d / "app/brain.py"; b.write_text(b.read_text(encoding="utf-8") + FAKE, encoding="utf-8")
    start(d); time.sleep(8); shot("setup"); print(windows()); ready(d / "app", 400); talk(d / "app")
    print("shortcut", (d / "app/shortcut_made.txt").read_text(), list((pathlib.Path.home() / "Desktop").glob("Steward*")))
    start(d); time.sleep(5); print("after second start", procs())
    if SYS == "Windows":
        import ctypes; h = ctypes.windll.user32.FindWindowW("TkTopLevel", "Steward"); ctypes.windll.user32.PostMessageW(h, 0x10, 0, 0); time.sleep(4); print("after close", procs(), windows()); kill()
        os.startfile(pathlib.Path.home() / "Desktop/Steward.lnk")
    else:
        kill(); print(subprocess.run(["open", str(pathlib.Path.home() / "Desktop/Steward.app")], capture_output=True))
    print("shortcut started", ready(d / "app", 60)); shot("shortcut"); print(windows(), procs()); kill()
else:
    import atexit; atexit.register(kill)
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 8099), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT / "docs/download")))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    d = prepare(old, "old"); c = d / "app/config.py"
    c.write_text(c.read_text(encoding="utf-8").replace("https://steward-ai.codeswap.workers.dev/download/", "http://127.0.0.1:8099/"), encoding="utf-8")
    start(d) if SYS == "Windows" else subprocess.Popen(["bash", START], cwd=d)
    for i in range(5): time.sleep(20); shot(f"old{i}"); print(i, [w[:2] for w in windows()], procs(), flush=True)
    ready(d / "app", 120); shot("updated"); print("windows", windows()); print("procs", procs()); print("marker", (d / "app/shortcut_made.txt").read_text()); kill()
