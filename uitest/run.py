import sys,os,queue,subprocess,time,ctypes,threading; sys.path.insert(0,os.getcwd())
import app
if app.WINDOWS: ctypes.windll.shcore.SetProcessDpiAwareness(1)
import pyautogui as pg; pg.PAUSE=0.02
target=subprocess.Popen([sys.executable,"uitest/target.py"]); time.sleep(3)
class B(app.Behind):
    def set_up(self): pass
    def start_program(self,args,**m): return super().start_program([sys.executable,"-u","uitest/worker.py"],**m)
app.Behind=B
C=app.make_window_class()
from PIL import ImageGrab
def bg(f): threading.Thread(target=f,daemon=True).start()
class T(C):
    job=""
    def on_log(self,text): print("LOG",text,flush=True); super().on_log(text)
    def on_job(self,name): self.job=name
    def spot(self): e=self.work_field.entry; return e.winfo_rootx()+40,e.winfo_rooty()+8
    def on_look(self,n):
        spot=self.spot()
        if self.job=="A" and n==0: bg(lambda: self.by_mouse(spot))
        if self.job=="B" and n==0: bg(self.by_key)
        if self.job=="C" and n==1: bg(self.take_over)
    def by_mouse(self,spot):
        time.sleep(3); pg.moveTo(*spot,duration=.6); pg.click(); time.sleep(.4)
        for c in "use the blue one":
            pg.press(c); time.sleep(.12)
        self.after(0,lambda:self.shot("typing")); time.sleep(.5); pg.press("enter"); print("USER sent",flush=True)
    def by_key(self):
        time.sleep(1.5); pg.hotkey('ctrl','shift','g'); time.sleep(.5)
        for c in "what is the time": pg.press(c); time.sleep(.2)
        pg.press("enter"); print("USER sent",flush=True)
    def take_over(self): time.sleep(1.5); pg.moveTo(300,300,duration=.5); pg.moveTo(420,250,duration=.4)
    def shot(self,name):
        print("STATE",name,self.geometry(),self.current_page,self.time_left["text"],"|",self.work_step["text"],flush=True)
        print("CHAT",[m["text"] for m in self.chat.messages if m["who"]=="you"],flush=True)
        if app.WINDOWS: self.leave_out(False)
        def snap():
            ImageGrab.grab().save(f"uitest/{name}.png")
            if app.WINDOWS and self.working and self.hidden: self.leave_out(True)
        self.after(120,snap)
    on_shot=shot
    def on_finish(self): self.after(300,self.close)
w=T(queue.Queue()); w.after(100000,w.close); w.mainloop(); time.sleep(1.2); target.kill()
import itertools
print("\n".join(k.replace("x"*20,"X20 ") for k,_ in itertools.groupby(open("uitest/target.log").read().splitlines())))
