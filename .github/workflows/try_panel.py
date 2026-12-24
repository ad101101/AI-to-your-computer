import sys,os,queue,subprocess,time,ctypes,threading,tempfile; sys.path.insert(0,os.getcwd())
import app
ctypes.windll.shcore.SetProcessDpiAwareness(1)
import pyautogui as pg; pg.PAUSE=0.02
H=".github/workflows/"; log=os.path.join(tempfile.gettempdir(),"g2.txt"); open(log,"w").close()
target=subprocess.Popen([sys.executable,H+"fake_game.py",log]); time.sleep(4)
class B(app.Behind):
    def set_up(self): pass
    def start_program(self,args,**m): return super().start_program([sys.executable,"-u",H+"panel_worker.py"],**m)
app.Behind=B
C=app.make_window_class()
class T(C):
    def on_log(self,text): print("LOG",text,flush=True); super().on_log(text)
    def on_look(self,n):
        e=self.work_field.entry; spot=(e.winfo_rootx()+40,e.winfo_rooty()+8)
        if n==0: threading.Thread(target=self.by_mouse,args=(spot,),daemon=True).start()
    def by_mouse(self,spot):
        time.sleep(5.5); open(log,"a").write("USER starts\n"); pg.moveTo(*spot,duration=.6); pg.click(); time.sleep(.4)
        for c in "go to the kitchen": pg.press(c); time.sleep(.12)
        pg.press("enter"); open(log,"a").write("USER sent\n"); print("USER sent",flush=True)
    def on_finish(self): self.after(300,self.close)
w=T(queue.Queue()); w.after(80000,w.close); w.mainloop(); time.sleep(1); target.kill()
t=open(log).read(); print(t)
before,after=t.split("USER starts")[0],t.split("USER sent")[-1]; mid=t.split("USER starts")[1].split("USER sent")[0]
bad=[]
for name,good in {"walked before":"down d" in before,"nothing pressed in the game while typing":"down" not in mid,"no letters of mine in the game":"down k" not in t and "down g" not in t,
  "key let go":t.count("down d")==t.count("up d"),"went on afterwards":"down w" in after,"clicked":"click Serve" in after}.items():
    print("PASS" if good else "FAIL",name); bad+=[name]*(not good)
sys.exit(len(bad))
