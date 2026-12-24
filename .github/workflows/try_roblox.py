import json, os, subprocess, sys, tempfile, time
import quick_click as q, roblox, safety, screen, steward, tools, window_link
os.environ["GROQ_API_KEY"] = "x"
HERE = os.path.dirname(os.path.abspath(__file__))
real = roblox._program
roblox._program = lambda w: "robloxplayerbeta.exe" if real(w) == "python.exe" else real(w)
said = []; screen.say = said.append
bad = []
def ok(name, good, *info):
    print("PASS" if good else "FAIL", name, *info, flush=True)
    if not good: bad.append(name)
print("no game:", steward.quick_game("can u play this roblox game"))
log = os.path.join(tempfile.gettempdir(), "game.txt"); open(log, "w").close()
game = subprocess.Popen([sys.executable, HERE + "/fake_game.py", log]); time.sleep(5)
butler = subprocess.Popen([sys.executable, "-c", "import tkinter as t;r=t.Tk();r.title('Steward');r.geometry('300x50+680+690');r.attributes('-topmost',1);t.Entry(r).pack();r.mainloop()"]); time.sleep(3)
ok("found", bool(roblox.find_window()), roblox.find_window())
for text, want in {"can u play this roblox game": "", "i have it opened play this": "", "its behind u": "", "play this": "", "play this roblox game and serve customers for 5 minutes": "and serve customers for 5 minutes",
                   "play this song": None, "play some music": None, "play the second video": None, "how do i play this roblox game": None, "play": None, "play krillion": None,
                   "don't play this roblox game": None, "play blox fruits on roblox": None, "open roblox": None}.items():
    ok(text, roblox.understand(text) == want, repr(roblox.understand(text)))
ok("minutes", [roblox._minutes(t) for t in ("", "for 5 minutes", "for an hour", "for 2 hours")] == [10, 5, 10, 30], roblox._minutes("for an hour"))
ok("can read", roblox._can_read())
g = roblox.find_window(); left, top, right, bottom = roblox._place(g)
at = lambda x, y, t: {"do": "click", "x": round(x / (right - left) * 1000), "y": round(y / (bottom - top) * 1000), "target": t}
clicked = lambda: open(log).read()
plans = [
 [{"do": "hold", "keys": ["w", "space"], "seconds": 1.5}, {"do": "hold", "keys": ["left"], "seconds": 0.5}, at(730, 520, "Serve")],
 [at(130, 420, "green button")],
 [at(130, 530, "blue button")],
 [{"do": "keys", "keys": ["enter"]}],
 [{"do": "hold", "keys": ["e"], "seconds": 0.5}],
 [at(460, 360, "Continue")],
 [at(250 + 390, 150 + 30, "X to close")],
 [at(730, 520, "Serve")]]
prompts = []
def fake(jpeg, prompt, most=500):
    prompts.append(prompt); time.sleep(0.5)
    if len(prompts) > len(plans): return json.dumps({"status": "done", "report": "Finished, sir.", "moves": []})
    return json.dumps({"see": "x", "plan": "p", "status": "playing", "moves": plans[len(prompts) - 1]})
screen._ask_groq = fake
old = roblox._refuse
def spy(t, x, y, rows, place):
    r = old(t, x, y, rows, place); print("   words:", [" ".join(w for w, _ in row) for row in rows], (x, y), r); return r
roblox._refuse = spy
# His own window has the keyboard at first, as after typing to him.
import ctypes
b = ctypes.windll.user32.FindWindowW(None, "Steward")
ctypes.windll.user32.SetForegroundWindow(b); screen._gui().click(740, 735); time.sleep(0.5)
print("front:", roblox._title(roblox._user32().GetForegroundWindow()))
window_link.active = True; window_link.send = lambda *a, **k: None
window_link.ask_window = lambda kind, **k: {"window": b, "clear": True, "keyboard": roblox._user32().GetForegroundWindow() == b} if kind == "make_room" else {}
screen._gui().moveTo(500, 400)
print("reply:", steward.quick_game("i have it opened play this"), said)
text = clicked(); print(text)
ok("walked", "up w 1." in text and "up space" in text and "up Left 0." in text)
ok("served twice", text.count("click Serve") == 2)
ok("no robux or ads", "799" not in text and "AD" not in text and "click Buy" not in text)
ok("closed the offer", "click X" in text)
ok("no enter", "Return" not in text)
print(prompts[-1][:900]); print("prompt letters:", len(prompts[-1]))
# taking the mouse over, and stop, half way through a hold
import threading
for name, act in (("mouse", lambda: screen._gui().moveRel(-200, 0)), ("stop", lambda: safety.panic("test"))):
    prompts.clear(); plans[:] = [[{"do": "hold", "keys": ["d"], "seconds": 6}]] * 9
    threading.Timer(6, act).start(); t = time.time(); reply = roblox.play("")
    ok(name, time.time() - t < 12 and ("mouse" in reply if name == "mouse" else "Stopped" in reply), reply, round(time.time() - t, 1))
    time.sleep(0.3); ok(name + " key up", clicked().count("down d") == clicked().count("up d"))
    safety.PANIC.clear()
ok("keep playing", roblox.understand("keep playing") == "")
game.kill(); butler.kill(); time.sleep(1)
print(roblox.play(""))
sys.exit(len(bad))
