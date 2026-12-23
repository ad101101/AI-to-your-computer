import sys, os, queue, subprocess, time, ctypes, threading, http.server, urllib.parse
sys.path.insert(0, os.getcwd())
if len(sys.argv) > 1:   # the part behind the window
    import window_link, safety, quick_click as q
    window_link.start(lambda: safety.panic("stop")); safety.set_confirm_function(lambda x: True)
    q.start(); window_link.send("ready"); time.sleep(9)
    for cmd in ("click begin descen", "click puffer party", "click far corner", "click themed packs"):
        window_link.send("heard", text=cmd); time.sleep(.4)
        safety.start_command(cmd); t = time.time(); before = q._hit(874, 660); print("RESULT", before, cmd, q.click(*q.understand(cmd)), f"{time.time()-t:.2f}s", q._hit(874, 660)); time.sleep(.8)
    window_link.send("finish"); time.sleep(2); sys.exit()
src = open(".github/workflows/try_click.py", encoding="utf8").read()
PAGE = src.split('PAGE = """')[1].split('"""')[0] + """<button onclick="hit('far')" onmousedown="hit('fardown')" style="position:fixed;right:20px;bottom:20px;width:260px;height:80px">Far Corner</button>"""
hits = []
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(s):
        u = urllib.parse.urlsplit(s.path)
        if u.path == "/hit": hits.append(u.query[2:])
        s.send_response(200); s.send_header("content-type", "text/html; charset=utf-8"); s.end_headers(); s.wfile.write(PAGE.encode())
    def log_message(s, *a): pass
threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", 8124), H).serve_forever, daemon=True).start()
import app, tools
ctypes.windll.shcore.SetProcessDpiAwareness(1)
subprocess.Popen([tools._windows_program_path("chrome.exe"), "--no-first-run", "--start-maximized", "http://127.0.0.1:8124/"]); time.sleep(8)
class B(app.Behind):
    def set_up(self): pass
    def start_program(self, args, **m): return super().start_program([sys.executable, "-u", __file__, "worker"], **m)
app.Behind = B
class T(app.make_window_class()):
    def on_log(self, text): print("LOG", text, flush=True); super().on_log(text)
    def on_finish(self): self.after(300, self.close)
w = T(queue.Queue()); w.after(60000, w.close); print("window", w.geometry()); w.mainloop()
time.sleep(1); print("HITS", hits); raise SystemExit(hits != ["begin", "puffer", "far", "canvas"])
