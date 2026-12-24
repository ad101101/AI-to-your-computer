import sys,time,json,os; sys.path.insert(0,os.getcwd())
import window_link, safety, screen, config, steward, voice
window_link.start(lambda: safety.panic("stop"))
def say(t): window_link.send("said",text=t); time.sleep(.3)
screen.say=say
ears=voice.TypedEars(); o=steward.Overhear(ears); screen.listen_start,screen.listen_stop=o.start,o.stop
window_link.send("ready"); time.sleep(1)
gui=screen._gui(); W,H=gui.size()
def at(x,y): return {"x":x*1000/W,"y":y*1000/H}
box=at(200,(150 if os.name=="nt" else 120)); step=[0]; plans=[]
def ask(jpeg,prompt):
    i=step[0]; step[0]+=1
    print("LOOK",i,[l for l in prompt.splitlines() if l.startswith("The owner added")],"|",prompt.split("so far:")[1].split("The picture")[0].strip().replace("\n"," / ")[-230:])
    window_link.send("look",n=i); time.sleep(think[0]); return json.dumps(plans[min(i,len(plans)-1)])
think=[1]
screen._helpers=lambda:[("gemini",ask)]
click={"do":"click","target":"text box",**box}
def job(name,p):
    step[0]=0; plans[:]=p; window_link.send("job",name=name)
    print("RESULT",name,screen.use_screen("test")); window_link.send("shot",name="after_"+name)
    print("LEFT",window_link.next_typed()); time.sleep(1.2)
done={"moves":[],"status":"done","report":"ok"}
job("A",[{"moves":[click,{"do":"type","text":"x"*500,"target":"box"}],"status":"working","left":1},
         {"moves":[{"do":"type","text":"END","target":"box"}],"status":"working","left":0},
         {"moves":[{"do":"type","text":"END","target":"box"}],"status":"working","left":0},done])
think[0]=4
job("B",[{"moves":[click,{"do":"type","text":"ZZZ","target":"box"}],"status":"working","left":1}]*2+[done])
think[0]=1
job("C",[{"moves":[{"do":"wait","seconds":1}]*4,"status":"working","left":3}]*4+[done])
window_link.send("finish"); time.sleep(2)
