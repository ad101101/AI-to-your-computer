import sys,time,json,os; sys.path.insert(0,os.getcwd())
import window_link, safety, screen, config
window_link.start(lambda: safety.panic("stop"))
said=[]
def say(t): said.append(t); window_link.send("said",text=t); time.sleep(1)
screen.say=say; screen.hide_window=True
def yes(q):
    with window_link.question(q):
        print("ASK",q); time.sleep(.6); window_link.send("shot",name="question"); a=window_link.wait_typed(5)
    return safety.is_yes(a)
safety.set_confirm_function(yes)
window_link.send("ready"); time.sleep(1.5)
gui=screen._gui(); W,H=gui.size()
def at(x,y): return {"x":x*1000/W,"y":y*1000/H}
bx,by=W-150,H-190
plans=[{"see":"a","moves":[{"do":"click","target":"text box",**at(200,(150 if os.name=="nt" else 120))},{"do":"type","text":"hello","target":"text box"}],"status":"working","left":2},
 {"see":"b","moves":[{"do":"click","target":"Play button",**at(bx,by)}],"status":"working","left":1},
 {"see":"c","moves":[{"do":"click","target":"Send","risky":True,**at(200,(150 if os.name=="nt" else 120))},{"do":"type","text":" there","target":"text box"}],"status":"working","left":0},
 {"see":"d","moves":[],"status":"done","report":"ok"}]
n=[0]
def ask(jpeg,prompt):
    open(f"uitest/look{n[0]}.jpg","wb").write(jpeg); window_link.send("shot",name=f"think{n[0]}")
    time.sleep(1.5); n[0]+=1; return json.dumps(plans[n[0]-1])
screen._helpers=lambda:[("gemini",ask)]
print("RESULT",screen.use_screen("test"))
time.sleep(.5); window_link.send("shot",name="after"); time.sleep(1.2)

with screen._out_of_the_picture(): screen.grab().save("uitest/full_left_out.png")
window_link.send("mini"); time.sleep(1.5); n[0]=1
print("RESULT2",screen.use_screen("test"))
time.sleep(1); window_link.send("shot",name="after_mini"); time.sleep(1.2)
window_link.send("back"); time.sleep(1)
h=(window_link.ask_window("make_room",spots=[]) or {}).get("window")
if os.name=="nt":
    from ctypes import windll,wintypes; q=wintypes.RECT(); windll.user32.GetWindowRect(wintypes.HWND(h),q)
    print("RESULT_GONE",screen._gone_from([(5,300)],h), screen._gone_from([((q.left+q.right)//2,(q.top+q.bottom)//2)],h))
print("SAID",said); window_link.send("back"); time.sleep(1); window_link.send("finish"); time.sleep(2)
