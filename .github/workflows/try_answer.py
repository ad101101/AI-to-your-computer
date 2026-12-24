import http.server, json, os, re, subprocess, threading, time, urllib.parse
import quick_answer as a, quick_click as q, tools, screen, safety, steward
TOP = """<title>%s</title><body style="background:#0b1424;color:#e8f4ff;font:22px 'Courier New';margin:30px"><script>function hit(n){fetch('/hit?n='+encodeURIComponent(n))}</script>"""
GAME = TOP % "Krillion" + """<iframe srcdoc="<a href=x>Learn more</a> about our bank <input placeholder='your email'>" style="position:absolute;right:0;bottom:0;width:300px;height:120px"></iframe>
<div id=d></div><script>
P=['Name a Christmas song or carol','Name a country in Africa','Name a colour'];i=0;tries=0
function ask(){d.innerHTML='<p>PROMPT '+(i+1)+' OF 3</p><h1>'+P[i]+'</h1><p id=m>25</p><input id=b autocomplete=off PLACE style="width:500px;height:50px;font-size:24px">';b.focus();
 b.onkeydown=e=>{if(e.key!='Enter'||!b.value)return;hit(b.value);if(i==1&&!tries++){m.textContent='not on our list, try again';b.value='';return}land()}}
function land(){d.innerHTML='<h1>LANDED</h1><p>+90 PTS</p><button style="font-size:30px" onclick="i++;i<3?ask():over()">DESCEND &#9660;</button>'}
function over(){d.innerHTML='<h1>GAME OVER</h1><p>Final depth 900m. Thanks for playing.</p>'}
ask()</script>"""
PAGES = {
 "game": GAME.replace("PLACE", 'placeholder="type an answer"'),
 "bare": GAME.replace("PLACE", ""),
 "button": TOP % "Quiz" + "<h1>What is the capital of France?</h1><input id=b value='old words' style='width:400px;height:40px'> <button onclick='hit(b.value)'>Submit answer</button>",
 "choice": TOP % "Quiz" + "<h1>Which one is a fruit?</h1>" + "".join(f"<button onclick=\"hit('{x}')\" style='width:300px;height:60px'>{x}</button><br>" for x in ("Hammer", "Mango", "Bicycle")),
 "canvas": TOP % "Drawn" + "<canvas id=c width=900 height=90></canvas><br><input id=b style='width:400px;height:40px' onkeydown=\"if(event.key=='Enter')hit(b.value)\"><script>x=c.getContext('2d');x.fillStyle='#fff';x.font='36px Consolas';x.fillText('Name a planet with rings',20,55)</script>",
 "login": TOP % "Sign in" + "<h1>What is your name?</h1><input><input type=password>",
 "chat": TOP % "WhatsApp" + "<h1>What time is dinner?</h1><input id=b onkeydown=\"if(event.key=='Enter')hit(b.value)\">",
 "none": TOP % "News" + "<h1>Nothing to see</h1><p>It rained today.</p>"}
hits = []
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(s):
        u = urllib.parse.urlsplit(s.path)
        if u.path == "/hit": hits.append(urllib.parse.unquote(u.query[2:]))
        s.send_response(200); s.send_header("content-type", "text/html; charset=utf-8"); s.end_headers(); s.wfile.write(PAGES.get(u.path[1:], "").encode())
    def log_message(s, *x): pass
threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", 8123), H).serve_forever, daemon=True).start()
ANSWERS = {"christmas": ["Gaudete"], "africa": ["Wakanda", "Lesotho"], "colour": ["C\u00e9ladon"], "france": ["Paris"], "planet": ["Saturn"]}
prompts = []
def fake(body):  # stands in for the AI, using only the text it gets
    p = body["messages"][0]["content"]; prompts.append(p); time.sleep(1)
    text = p.split("from top to bottom:\n")[1].split("\n\nReply with")[0]; low = text.lower()
    n = lambda kind, name: next((int(m[1]) for m in re.finditer(rf"\[{kind} (\d+)\] (.*)", text) if name in m[2].lower()), None)
    plan = {"state": "none", "answer": None}
    if "game over" in low: plan["state"] = "over"
    elif "landed" in low: plan.update(state="between", next=n("button", "descend"))
    elif "fruit" in low: plan.update(state="question", question="fruit", choice=n("button", "mango"))
    else:
        for k, v in ANSWERS.items():
            if k in low:
                left = [x for x in v if not re.search(r"Already handed in.*" + x, p)]
                boxes = [i for i, t in re.findall(r"\[box (\d+)\] (.*)", text) if "email" not in t]
                plan.update(state="question", question=k, answer=(left or v)[0], box=int(boxes[0]) if boxes else None, submit=n("button", "submit"))
    return json.dumps(plan)
screen._post_groq = fake; os.environ["GROQ_API_KEY"] = "x"
said = []; screen.say = said.append
safety.set_confirm_function(lambda x: (asked.append(x), False)[1]); asked = []
q.start()
chrome = tools._windows_program_path("chrome.exe")
bad, first = 0, True
def go(page, cmd, expect, says):
    global bad, first
    subprocess.Popen([chrome, "--no-first-run", "--no-default-browser-check", "--start-maximized", f"http://127.0.0.1:8123/{page}"])
    time.sleep(12 if first else 3); first = False
    hits.clear(); safety.start_command(cmd); t = time.time()
    if os.environ.pop("DEBUG", None):
        w, own = q._windows()
        for k in range(8):
            n = q._names(w); print(f"{time.time()-t:.1f}", len(n), [i for i in n if i[2] in ("Document", "Edit")]); time.sleep(.2)
        print("words", [" ".join(a for a, _ in l) for l in q._words(own)])
        t = time.time()
        from PIL import Image; import base64, io
        g = screen.grab(); g.thumbnail((640, 480)); b = io.BytesIO(); g.save(b, "JPEG", quality=40); print("IMG" + base64.b64encode(b.getvalue()).decode())
    r = a.answer(a.understand(cmd)); took = time.time() - t; time.sleep(.5)
    shown = "NOT_HERE" if r is a.NOT_HERE else r
    ok = hits == expect and shown == says; bad += not ok
    print("PASS" if ok else "FAIL", page, cmd, "->", shown, hits, f"{took:.1f}s")
    if not ok and prompts: print(prompts[-1].split("bottom:")[1][:900], a._focused())
go("game", "answer this", ["Gaudete"], "I answered Gaudete, sir.")
go("bare", "answer all of these problems", ["Gaudete", "Wakanda", "Lesotho", "C\u00e9ladon"], "I answered 3 questions, sir. That was the last one.")
go("button", "answer the question", ["Paris"], "I answered Paris, sir.")
go("choice", "answer this", ["Mango"], "I answered Mango, sir.")
go("bare", "click descend and keep going", ["Gaudete", "Wakanda", "Lesotho", "C\u00e9ladon"], "I answered 3 questions, sir. That was the last one.")
go("canvas", "answer this", ["Saturn"], "I answered Saturn, sir.")
go("login", "answer this", [], "NOT_HERE")
go("chat", "answer this", [], "NOT_HERE")
safety.start_command("answer this"); print("CHAT", a.just_play(), screen._needs_yes({"do": "keys", "keys": ["enter"], "why": "send"}))
go("none", "answer this", [], None)
safety.start_command("open the news"); print("NEWS", screen._needs_yes({"do": "keys", "keys": ["enter"], "why": "send"})); safety.start_command("play this game"); print("GAME", screen._needs_yes({"do": "keys", "keys": ["enter"], "why": "send"}))
print("asked", asked, "said", said); print(prompts[0].split("Reply with")[0]); raise SystemExit(bad)
