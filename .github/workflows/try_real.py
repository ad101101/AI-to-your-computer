import base64, io, json, os, re, subprocess, time
import quick_answer as a, quick_click as q, tools, screen, safety
def shot(tag):
    g = screen.grab(); g.thumbnail((800, 600)); b = io.BytesIO(); g.save(b, "JPEG", quality=45); print("IMG", tag, base64.b64encode(b.getvalue()).decode())
def dump(tag, pic=False):
    t = time.time(); p = a.Page(pic); print(f"--- {tag} {time.time()-t:.1f}s title={p.title!r}\n{p.text}"); return p
KNOW = {"age": ["Saturn", "carriage", "cage"], "christmas": ["Saturn", "Gaudete", "Jingle Bells"], "trim": ["hedge", "budget"], "coastline": ["Gabon", "France"]}
GUESS = ["water", "John", "apple", "dog", "London"]
def fake(body):
    p = body["messages"][0]["content"]; text = p.split("from top to bottom:\n")[1].split("\n\nReply with")[0]; time.sleep(1)
    handed = re.findall(r"Already handed in.*?: (.*?)\. If", p); print("AI", body["model"], len(p) // 4, "tokens", handed, "|", text.replace("\n", " / ")[:900])
    boxes = re.findall(r"\[box (\d+)\] (.*)", text)
    if not boxes:
        go = next((int(m[1]) for w in ("begin|start|play", "chapter|entry", "next|turn|continue|open") for m in re.finditer(r"\[button (\d+)\] (.*)", text) if re.search(w, m[2], re.I) and not re.search("how to|again|unlock|\\$", m[2], re.I)), None)
        return json.dumps({"state": "between", "answer": None, "next": go} if go else {"state": "over", "answer": None})
    ask = next((l for l in text.split("\n") if len(l) > 14 and l[0] != '[' and not re.search("Krillion|PROMPT|ENTRY|fade|sink|sunlight|echo", l)), "?")
    opts = next((v for k, v in KNOW.items() if k in ask.lower()), GUESS)
    left = [x for x in opts if not handed or x not in handed[0]] or opts
    return json.dumps({"state": "question", "question": ask, "answer": left[0], "box": int(boxes[0][0])})
screen._post_groq = fake; os.environ["GROQ_API_KEY"] = "x"
safety.set_confirm_function(lambda x: (print("ASKED", x), False)[1])
q.start()
subprocess.Popen([tools._windows_program_path("chrome.exe"), "--no-first-run", "--no-default-browser-check", "--start-maximized", "https://krillion.io/lexicon"])
time.sleep(14); safety.start_command("click reject all"); print("COOKIES", q.click("click", "Reject all")); time.sleep(2)
said = []; screen.say = said.append
for c in ("just let it play", "play this word game", "please play the game for me", "answer them", "play some music", "what game is this", "open youtube"): print("WANTS", c, a.understand(c))
safety.start_command("click write"); print("JUST", a.just_play(), a.just_play("WRITE"), a.just_play("Buy now"), a.just_play("Send"), screen._needs_yes({"do": "keys", "keys": ["enter"], "why": "send", "risky": True}), screen._needs_yes({"do": "click", "target": "WRITE", "risky": True}), "|", screen._needs_yes({"do": "click", "target": "Unlock for $5", "risky": True}), "|", screen._needs_yes({"do": "keys", "keys": ["ctrl", "enter"]}))
safety.start_command("just let it play")
t = time.time(); r = screen.use_screen("Play the word game on the page"); print("ANSWER", r, f"{time.time()-t:.1f}s", said)
shot("end"); dump("end")
