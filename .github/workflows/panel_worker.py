import sys,time,json,os; sys.path.insert(0,os.getcwd())
import window_link, safety, screen, steward, voice, roblox
os.environ["GROQ_API_KEY"]="x"
real=roblox._program; roblox._program=lambda w:"robloxplayerbeta.exe" if real(w)=="python.exe" else real(w)
window_link.start(lambda: safety.panic("stop"))
def say(t): window_link.send("said",text=t); time.sleep(.3)
screen.say=say
ears=voice.TypedEars(); o=steward.Overhear(ears); screen.listen_start,screen.listen_stop=o.start,o.stop
window_link.send("ready"); time.sleep(1)
n=[0]
def ask(jpeg,prompt,most=500):
    i=n[0]; n[0]+=1; print("LOOK",i,[l for l in prompt.splitlines() if l.startswith("They added")])
    window_link.send("look",n=i); time.sleep(1)
    if "kitchen" not in prompt: return json.dumps({"moves":[{"do":"hold","keys":["d"],"seconds":6}]*3,"status":"playing"})
    if n[0]>5 or (n.append(1) or len(n))>2: return json.dumps({"moves":[],"status":"done","report":"In the kitchen."})
    g=roblox._place(roblox.find_window())
    return json.dumps({"status":"playing","moves":[{"do":"hold","keys":["w"],"seconds":1},{"do":"click","x":730/(g[2]-g[0])*1000,"y":520/(g[3]-g[1])*1000,"target":"Serve"}]})
screen._ask_groq=ask
print("RESULT",steward.quick_game("play this roblox game")); time.sleep(1)
window_link.send("finish"); time.sleep(2)
