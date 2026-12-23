import sys,os,queue,subprocess,time,ctypes; sys.path.insert(0,os.getcwd())
import app
if app.WINDOWS: ctypes.windll.shcore.SetProcessDpiAwareness(1)
target=subprocess.Popen([sys.executable,"uitest/target.py"]); time.sleep(3)
class B(app.Behind):
    def set_up(self): pass
    def start_program(self,args,**m): return super().start_program([sys.executable,"-u","uitest/worker.py"],**m)
app.Behind=B
C=app.make_window_class()
class T(C):
    def on_log(self,text): print("LOG",text,flush=True); super().on_log(text)
    def on_question(self,number,text):
        super().on_question(number,text)
        def yes(): self.focus_force(); self.answer(True)   # as if Yes was clicked: we get the keyboard
        self.after(1500,yes)
    def on_shot(self,name):
        print("STATE",name,self.geometry(),self.state(),self.current_page,"top",self.attributes("-topmost"),"alpha",self.attributes("-alpha"),"hidden",self.hidden,self.time_left["text"],"|",self.work_step["text"],flush=True)
        if app.WINDOWS: self.leave_out(False)
        def snap():
            from PIL import ImageGrab
            ImageGrab.grab().save(f"uitest/{name}.png")
            if app.WINDOWS and self.working and self.hidden: self.leave_out(True)
        self.after(120,snap)
    def on_mini(self): self.iconify()
    def on_back(self): self.deiconify(); self.after(400,lambda: print("STATE after_back",self.geometry(),self.state(),flush=True))
    def on_finish(self): self.after(300,self.close)
w=T(queue.Queue()); w.after(90000,w.close); w.mainloop(); time.sleep(1.2); target.kill()
print(open("uitest/target.log").read())
