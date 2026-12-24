import base64, io, json, os, re, subprocess, time
import quick_answer as a, quick_click as q, tools, screen, safety
def shot(tag):
    g = screen.grab(); g.thumbnail((800, 600)); b = io.BytesIO(); g.save(b, "JPEG", quality=45); print("IMG", tag, base64.b64encode(b.getvalue()).decode())
def dump(tag, pic=False):
    t = time.time(); p = a.Page(pic); print(f"--- {tag} {time.time()-t:.1f}s title={p.title!r}\n{p.text}"); return p
def fake(body):
    p = body["messages"][0]["content"]; print("PROMPT>>", p.split("from top to bottom:\n")[1].split("\n\nReply with")[0]); time.sleep(1)
    boxes = re.findall(r"\[box (\d+)\] (.*)", p)
    if not boxes: return '{"state":"none","answer":null}'
    return json.dumps({"state": "question", "question": "q", "answer": "Saturn", "box": int(boxes[0][0])})
screen._post_groq = fake; os.environ["GROQ_API_KEY"] = "x"
safety.set_confirm_function(lambda x: (print("ASKED", x), False)[1])
q.start()
subprocess.Popen([tools._windows_program_path("chrome.exe"), "--no-first-run", "--no-default-browser-check", "--start-maximized", "https://krillion.io/"])
time.sleep(14); shot("open"); dump("open")
for name in ("daily dive", "begin descent"):
    safety.start_command("click " + name); t = time.time(); print("CLICK", name, q.click("click", name), f"{time.time()-t:.1f}"); time.sleep(2.5); shot(name.replace(" ", "")); dump(name)
t = time.time(); r = a.answer("one"); print("ANSWER", "NOT_HERE" if r is a.NOT_HERE else r, f"{time.time()-t:.1f}"); time.sleep(1.5); shot("answered"); dump("after answer")
time.sleep(24); shot("later"); dump("later")
