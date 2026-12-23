import os, subprocess, time, ctypes, traceback
import win32com.client as wc, win32gui
from PIL import ImageGrab
import word_app as w, safety
os.environ["GROQ_API_KEY"] = "x"
def job(changes, **more):
    w._ask = lambda h, p: (globals().__setitem__("prompt", p), {"changes": changes, "report": "ok", **more})[1]
    t = time.time(); r = w.work_in_word("test"); print(f"({time.time()-t:.1f}s) {r}")
    return r
print("closed:", job([]))
app = wc.DispatchEx("Word.Application"); app.Visible = True; app.DisplayAlerts = 0
import win32process, pywintypes
def clear_boxes():
    for _ in range(40):
        def show(h, _):
            if win32gui.IsWindowVisible(h) and win32gui.GetClassName(h) in ("NUIDialog", "#32770"):
                print("box:", win32gui.GetClassName(h), win32gui.GetWindowText(h)); win32gui.PostMessage(h, 0x10, 0, 0)
        win32gui.EnumWindows(show, None)
        time.sleep(0.5)
time.sleep(6); ImageGrab.grab().save("first.png"); __import__("threading").Thread(target=clear_boxes, daemon=True).start(); time.sleep(8)
doc = app.Documents.Add()
doc.Content.Text = "\r".join(["___Yo estaba en el centro comercial.______ (¿Dónde?)", "____Mis amigos estaron conmigo______", "Link: here is estaron again", "", "Last one"])
doc.Hyperlinks.Add(doc.Range(doc.Paragraphs(3).Range.Start, doc.Paragraphs(3).Range.Start+4), "https://example.com/a/long/address")
doc.Paragraphs(2).Range.Italic = True
t = doc.Tables.Add(doc.Range(doc.Content.End-1, doc.Content.End-1), 2, 2); t.Cell(1,1).Range.Text = "cell uno"; t.Cell(2,2).Range.Text = "cell dos"
path = os.path.abspath("worksheet.docx"); doc.SaveAs(path)
note = subprocess.Popen(["notepad.exe"]); time.sleep(3)
front = win32gui.GetForegroundWindow(); mouse = win32gui.GetCursorPos()
before = doc.Content.Text
paras = w._read()["paragraphs"]; print(list(enumerate(paras, 1)))
cell = paras.index("cell dos") + 1
job([{"p":2,"old":"estaron","new":"estaban"},{"p":3,"old":"estaron","new":"estaban"},{"p":4,"old":"","new":"Uno: \u00e1\u00f1\u20ac.\nDos."},
     {"p":cell,"old":"dos","new":"tres"},{"p":cell,"old":"","new":" fin"},{"p":1,"mark":"Yo estaba","bold":True}])
print(prompt[-500:])
print(repr(doc.Content.Text)); print("italic kept:", doc.Paragraphs(2).Range.Italic, "bold:", doc.Range(3, 12).Bold)
t=time.time(); print(w.quick("highlight ewht u changed"), f"{time.time()-t:.1f}s")
def marked():
    out, r = [], doc.Content; r.Find.ClearFormatting(); r.Find.Highlight = True
    while r.Find.Execute("") and len(out) < 20: out.append(r.Text); r.Collapse(0)
    return out
print("highlighted:", marked()); ImageGrab.grab().save("shot.png")
print("front window same:", front == win32gui.GetForegroundWindow(), win32gui.GetWindowText(front), "mouse same:", mouse == win32gui.GetCursorPos())
print(w.quick("remove the highlights"), marked())
print("undos:", doc.Undo(1), doc.Undo(1), doc.Undo(1), "back to start:", doc.Content.Text == before)
print("file unsaved:", not doc.Saved)
job([{"p":2,"old":"amigos","new":"amigas"}], highlight_changes="green", save=True); print(marked(), "saved:", doc.Saved)
doc.TrackRevisions = True
job([{"p":2,"old":"amigas","new":"primas"}]); print("revisions", doc.Revisions.Count, w.quick("highlight what you changed"), marked())
doc.TrackRevisions = False
safety.PANIC.set(); print("panic:", job([{"p":5,"old":"Last","new":"First"}]), "|", doc.Paragraphs(5).Range.Text); 
try: print(w._word({"do":"change","doc":path,"changes":[{"id":0,"p":1,"start":0,"nth":1,"before":"","end":False,"old":"___","new":"X"}]*400,"save":False}))
except w.Problem as e: print("panic midway:", e)
safety.PANIC.clear(); print(repr(doc.Paragraphs(1).Range.Text[:12]))
big = app.Documents.Add(); big.Content.Text = "\r".join(f"Line {i} with some words in it." for i in range(1500)); big.Activate()
job([{"p":1400,"old":"some","new":"many"}])
big.Protect(3); job([{"p":1,"old":"Line","new":"X"}]); big.Unprotect()
app.Quit(0); note.kill()
# Word that never lost focus, so it isn't in the list of running programs: the window way
exe = r"C:\Program Files\Microsoft Office\root\Office16\WINWORD.EXE"
subprocess.Popen([exe, "/q", path]); time.sleep(10); clear_boxes(); ImageGrab.grab().save("own.png")
r = subprocess.run(["powershell","-NoProfile","-Command","try{[void][Runtime.InteropServices.Marshal]::GetActiveObject('Word.Application');'listed'}catch{'not listed'}"],capture_output=True,text=True); print(r.stdout)
job([{"p":2,"old":"conmigo","new":"contigo"}])
src = open("word_edit.ps1").read(); open("word_edit.ps1","w").write(src.replace("GetActiveObject('Word.Application')","GetActiveObject('Nope.Nope')"))
print("window way:"); job([{"p":2,"old":"contigo","new":"conmigo"}])
