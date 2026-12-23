import sys, threading, time
from pathlib import Path
import reader, tools, voice, safety
print(sys.version)
d = Path.home() / "Documents"; d.mkdir(exist_ok=True)
objs = ["<</Type/Catalog/Pages 2 0 R>>", "<</Type/Pages/Kids[3 0 R]/Count 1>>",
        "<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>"]
s = "BT /F1 12 Tf 72 700 Td (Good evening from a PDF.) Tj ET"
objs += [f"<</Length {len(s)}>>stream\n{s}\nendstream", "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
(d / "Caf\u00e9 essay.pdf").write_bytes(("%PDF-1.4\n" + "".join(f"{i} 0 obj{o}endobj\n" for i, o in enumerate(objs, 1)) + "trailer<</Root 1 0 R>>").encode())
print(tools.run_tool("read_text_file", {"path": "caf\u00e9 essay"}))
print(tools.run_tool("read_file_aloud", {"path": "latest pdf"}))
try:
    sound = voice.Mouth._edge_sound("Good evening from a PDF.")
    print("REAL VOICE", len(sound[0]) / sound[1], "seconds")
except Exception as e:
    print("voice failed", type(e), e)
m = voice.Mouth(silent=True); m.edge_ok = True; m.silent = False
played = []
m._play = lambda samples, rate: played.append(len(samples) / rate)
m._system_say = lambda t: played.append(t)
reader.read_out(m); print("played", played, "left", reader.unfinished())
assert played and "PDF" in tools.run_tool("read_text_file", {"path": "caf\u00e9 essay"})[0]
