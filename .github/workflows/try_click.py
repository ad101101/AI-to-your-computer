import http.server, subprocess, threading, time, urllib.parse, json
import quick_click as q, tools, screen, safety, steward
PAGE = """<title>game</title><body style="background:#0b1424;color:#e8f4ff;font:22px 'Courier New';margin:30px">
<script>function hit(n){fetch('/hit?n='+n)}</script>
<h1>KRILLION</h1>
<button onclick="hit('puffer')" style="width:500px;height:70px">PUFFER PARTY <small>10,652 playing</small></button><br><br>
<button onclick="hit('begin')" style="width:700px;height:80px;letter-spacing:6px;background:#0b1424;color:#fff;font:28px 'Courier New'">&#9660; BEGIN DESCENT &#9660;</button><br><br>
<button onclick="hit('edit1')">Edit</button> <button onclick="hit('edit2')">Edit</button> <button onclick="hit('send')">Send</button>
<br><br><canvas id=c width=700 height=90 onclick="hit('canvas')"></canvas>
<script>x=c.getContext('2d');x.fillStyle='#123';x.fillRect(0,0,700,90);x.fillStyle='#fff';x.font='30px Consolas';x.letterSpacing='4px';x.fillText('THEMED PACKS',220,55)</script>"""
hits = []
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(s):
        u = urllib.parse.urlsplit(s.path)
        if u.path == "/hit": hits.append(u.query[2:])
        s.send_response(200); s.send_header("content-type", "text/html; charset=utf-8"); s.end_headers(); s.wfile.write(PAGE.encode())
    def log_message(s, *a): pass
threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", 8123), H).serve_forever, daemon=True).start()
q.start()
subprocess.Popen([tools._windows_program_path("chrome.exe"), "--no-first-run", "--no-default-browser-check", "--start-maximized", "http://127.0.0.1:8123/"])
time.sleep(12)
t = time.time(); w, own = q._windows(); print("window", w, own)
n = q._names(w); print("names", len(n), f"{time.time()-t:.2f}s", [i for i in n if i[2] == "Button"][:20])
t = time.time(); r = q._words(own); print("words", f"{time.time()-t:.2f}s", [" ".join(a for a, _ in l) for l in r][:30])
asked = []; answer = [False]
safety.set_confirm_function(lambda x: (asked.append(x), answer[0])[1])
bad = 0
def go(cmd, hit, says):
    global bad
    hits.clear(); safety.start_command(cmd); t = time.time()
    want = q.understand(cmd); reply = q.click(*want); took = time.time() - t; time.sleep(.6)
    ok = hits == ([hit] if hit else []) and (reply or "").startswith(says) and bool(reply) == bool(says); bad += not ok
    print("PASS" if ok else "FAIL", cmd, "->", reply, hits, f"{took:.2f}s")
go("click begin descen", "begin", "Done")
go("click puffer party", "puffer", "Done")
go("click themed packs", "canvas", "Done")
go("click edit", None, "")
go("click purple monkey", None, "")
go("click send", None, "Very good"); answer[0] = True
go("click the send button", "send", "Done"); print(asked)
bad += len(asked) != 2
t = time.time(); text = q.as_text(); print(f"as_text {time.time()-t:.2f}s\n{text}"); bad += "BEGIN DESCENT" not in text
raise SystemExit(bad)
