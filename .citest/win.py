# Drives the real window with a pretend Steward behind it.
import sys, os, time, subprocess, threading, queue, json
from pathlib import Path
ROOT=Path(sys.argv[1]).resolve(); OUT=Path(sys.argv[2]).resolve(); sys.path.insert(0,str(ROOT)); os.chdir(ROOT)
sys.argv=["app.py"]
import app
sent=[]
app.Behind.run=lambda self:(self.tell("ready"),self.tell("status",now="listening"))
app.Behind.send=lambda self,kind,**d: sent.append((kind,d))
app.Behind.awake=lambda self: True
app.ICON_PLACE.unlink(missing_ok=True)
WIN=os.name=="nt"
if WIN:
    import ctypes; ctypes.windll.shcore.SetProcessDpiAwareness(1)
ev=queue.Queue(); holder={"now":lambda:ev}; lock=app.only_one(holder)
w=app.make_window_class()(ev); w.lock=lock; holder["now"]=lambda:w.events
def wait(s=0.8):
    end=time.time()+s
    while time.time()<end: w.update(); time.sleep(.01)
bad=0
def check(name,ok,info=""):
    global bad; bad+=not ok; print("PASS" if ok else "FAIL",name,info,flush=True)
def shot(n):
    try:
        if WIN or sys.platform=="darwin":
            from PIL import ImageGrab; ImageGrab.grab().save(OUT/f"{n}.png")
        else: subprocess.run(["import","-window","root",str(OUT/f"{n}.png")])
    except Exception as e: print("noshot",e)
def key(*a):
    p=subprocess.Popen([sys.executable,str(ROOT/"app.py"),*a])
    while p.poll() is None: wait(.05)
    wait(1.2)
def click(b="<Button-1>",r="<ButtonRelease-1>",dx=0,dy=0):
    c=w.icon.canvas
    c.event_generate(b,x=20,y=20,rootx=w.icon.winfo_x()+20,rooty=w.icon.winfo_y()+20)
    if dx: c.event_generate("<B1-Motion>",x=20+dx,y=20+dy,rootx=w.icon.winfo_x()+20+dx,rooty=w.icon.winfo_y()+20+dy)
    c.event_generate(r); wait(1)
wait(2)
w.focus_force(); wait(.5)
print("icon at",w.icon.geometry(),"screen",w.winfo_screenwidth())
shot("open")
check("window open and in front",w.in_front())
key("--key"); check("key closes it",w.state()=="withdrawn" and w.put_away,w.state()); shot("closed")
check("told Steward",("put_away",{"on":True}) in sent)
check("icon still there",w.icon.winfo_viewable()==1 and w.icon.winfo_x()>w.winfo_screenwidth()/2)
key("--key"); check("key opens it",w.state()=="normal" and not w.put_away and ("called",{}) in sent)
check("in front again",w.in_front())
key(); check("shortcut never closes it",w.state()=="normal")
click(); check("icon click closes",w.state()=="withdrawn",w.state())
key(); check("shortcut opens it",w.state()=="normal")
w.close_up(); wait()
w.on_question(1,"Delete it?"); wait(); check("question opens it",w.is_open())
w.on_question_over(); wait(); check("closed again after",w.state()=="withdrawn" and w.put_away)
w.on_working("Looking"); wait(); check("panel shows, icon away",w.is_open() and w.icon.winfo_x()<-1000,w.icon.geometry())
w.on_work_over(); wait(); check("closed after the job, icon back",w.state()=="withdrawn" and w.icon.winfo_x()>0,w.icon.geometry())
w.on_photo(True,1); wait(); check("icon not in his pictures",w.icon.winfo_x()<-1000)
w.on_photo(False,1); wait(); check("icon back",w.icon.winfo_x()>0)
click(dx=-200,dy=150); check("drag moves, does not open",w.state()=="withdrawn" and app.ICON_PLACE.exists(),w.icon.geometry())
w.mic_switched=0; w.switch_mic(); wait(); shot("micoff")
w.on_show(); wait(); w.iconify(); wait(); w.on_question(2,"x"); wait(); w.on_question_over(); wait()
check("minimized stays minimized",w.state()=="iconic")
w.on_show(); wait(); check("opens from minimized",w.in_front())
w.on_photo(True); w.on_photo(False); wait(); check("quick picture leaves icon in place",w.icon.winfo_x()>0)
if WIN:
    U=ctypes.windll.user32
    def hot():
        for k in (0x11,0x10,0x47): U.keybd_event(k,0,0,0); time.sleep(.03)
        for k in (0x47,0x10,0x11): U.keybd_event(k,0,2,0); time.sleep(.03)
        wait(5)
    subprocess.run([sys.executable,"make_shortcut.py"]); wait(3)
    w.on_show(); wait(); check("before real key",w.in_front())
    hot(); check("REAL Ctrl+Shift+G closes",w.state()=="withdrawn",w.state())
    hot(); check("REAL Ctrl+Shift+G opens",w.in_front(),w.state())
    n=subprocess.Popen(["notepad"]); wait(3); fg=U.GetForegroundWindow(); check("notepad in front",not w.in_front())
    x,y=w.icon.winfo_x()+20,w.icon.winfo_y()+20
    def real_click(): U.SetCursorPos(x,y); wait(.2); U.mouse_event(2,0,0,0,0); wait(.1); U.mouse_event(4,0,0,0,0); wait(1.2)
    ic=U.GetAncestor(w.icon.winfo_id(),2)
    print("ids main",w.handle(),"icon",ic,"style",hex(U.GetWindowLongW(ic,-20)),"root frame",w.icon.wm_frame())
    op=w.icon.press; w.icon.canvas.bind("<Button-1>",lambda e:(print("press fg",U.GetForegroundWindow(),"at",e.x_root,e.y_root,time.time()),op(e)))
    oc=w.open_or_close; w.open_or_close=lambda:(print("toggle fg",U.GetForegroundWindow(),w.in_front(),time.time()),oc())
    real_click(); check("REAL icon click brings him to front",w.in_front())
    real_click(); check("REAL icon click closes",w.state()=="withdrawn",w.state())
    check("notepad gets the keyboard back (icon)",U.GetForegroundWindow()==fg)
    hot(); check("key opens over notepad",w.in_front())
    hot(); check("notepad gets the keyboard back (key)",w.state()=="withdrawn" and U.GetForegroundWindow()==fg)
    U.SetCursorPos(x,y); wait(.4); U.mouse_event(2,0,0,0,0); wait(.1)
    for i in range(1,9): U.SetCursorPos(x-i*20,y+i*10); wait(.05)
    U.mouse_event(4,0,0,0,0); wait(1); check("REAL drag keeps notepad in front",w.state()=="withdrawn" and U.GetForegroundWindow()==fg,w.icon.geometry())
    x,y=x-160,y+80
    real_click(); check("REAL icon click opens again",w.in_front())
    w.close_up(); wait(); U.SetForegroundWindow(fg); wait(); fg=U.GetForegroundWindow()
    w.on_photo(True); wait(); w.on_photo(False); wait(); check("icon never takes the keyboard",U.GetForegroundWindow()==fg)
    shot("notepad"); n.kill(); w.on_show(); wait()
    w.state("zoomed"); wait(); w.close_up(); wait(); w.on_show(); wait(); check("full size comes back",w.state()=="zoomed",w.state())
app.ICON_PLACE.write_text("99999 5"); w.place_icon(); wait(); check("lost place goes to top right",0<w.icon.winfo_x()<w.winfo_screenwidth())
app.ICON_PLACE.unlink(); w.close(); print("bad",bad); sys.exit(bool(bad))
