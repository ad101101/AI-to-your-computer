import os, time, threading, zipfile
import win32com.client as wc, win32gui
import word_app as w, safety
os.environ["GROQ_API_KEY"] = "x"
NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
 'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" '
 'xmlns:wpi="http://schemas.microsoft.com/office/word/2010/wordprocessingInk" xmlns:wpg="http://schemas.microsoft.com/office/word/2010/wordprocessingGroup" '
 'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape" xmlns:wpc="http://schemas.microsoft.com/office/word/2010/wordprocessingCanvas" mc:Ignorable="w14"')
E9 = 914400
def ink(x=0): return f'<w14:contentPart bwMode="auto" r:id="rId9"><w14:nvContentPartPr><w14:cNvPr id="{50+x}" name="Ink {x}"/><w14:cNvContentPartPr/></w14:nvContentPartPr><w14:xfrm><a:off x="{x*E9}" y="0"/><a:ext cx="{E9}" cy="{E9//2}"/></w14:xfrm></w14:contentPart>'
def box(x): return f'<wps:wsp><wps:cNvSpPr/><wps:spPr><a:xfrm><a:off x="{x*E9}" y="0"/><a:ext cx="{E9}" cy="{E9//2}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></wps:spPr><wps:bodyPr/></wps:wsp>'
n = 0
def drawing(kind, req, body, inline=False):
    global n; n += 1
    gd = f'<a:graphic><a:graphicData uri="http://schemas.microsoft.com/office/word/2010/{kind}">{body}</a:graphicData></a:graphic>'
    head = f'<wp:extent cx="{2*E9}" cy="{E9//2}"/>'
    if inline: d = f'<wp:inline distT="0" distB="0" distL="0" distR="0">{head}<wp:docPr id="{n}" name="D{n}"/><wp:cNvGraphicFramePr/>{gd}</wp:inline>'
    else: d = (f'<wp:anchor distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="{n}" behindDoc="0" locked="0" layoutInCell="1" allowOverlap="1"><wp:simplePos x="0" y="0"/>'
      f'<wp:positionH relativeFrom="column"><wp:posOffset>{n*300000}</wp:posOffset></wp:positionH><wp:positionV relativeFrom="paragraph"><wp:posOffset>0</wp:posOffset></wp:positionV>{head}<wp:wrapNone/><wp:docPr id="{n}" name="D{n}"/><wp:cNvGraphicFramePr/>{gd}</wp:anchor>')
    return f'<w:r><mc:AlternateContent><mc:Choice Requires="{req}"><w:drawing>{d}</w:drawing></mc:Choice><mc:Fallback/></mc:AlternateContent></w:r>'
grp = lambda b: f'<wpg:wgp><wpg:cNvGrpSpPr/><wpg:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{2*E9}" cy="{E9//2}"/><a:chOff x="0" y="0"/><a:chExt cx="{2*E9}" cy="{E9//2}"/></a:xfrm></wpg:grpSpPr>{b}</wpg:wgp>'
I = "wordprocessingInk"; G = "wordprocessingGroup"
def make(path, runs):
    ps = "".join(f'<w:p>{r}<w:r><w:t>{i}. What is the volume of silver?</w:t></w:r></w:p>' for i, r in enumerate(runs, 1))
    trace = ", ".join(f"{i*40} {(i%7)*60}" for i in range(40))
    REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/ink/ink1.xml" ContentType="application/inkml+xml"/></Types>')
        z.writestr("_rels/.rels", f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{REL}/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/_rels/document.xml.rels", f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId9" Type="{REL}/customXml" Target="ink/ink1.xml"/></Relationships>')
        z.writestr("word/ink/ink1.xml", f'<inkml:ink xmlns:inkml="http://www.w3.org/2003/InkML"><inkml:definitions><inkml:context xml:id="ctx0"><inkml:inkSource xml:id="inkSrc0"><inkml:traceFormat><inkml:channel name="X" type="integer" min="-2147483648" max="2147483647" units="cm"/><inkml:channel name="Y" type="integer" min="-2147483648" max="2147483647" units="cm"/></inkml:traceFormat><inkml:channelProperties><inkml:channelProperty channel="X" name="resolution" value="1000" units="1/cm"/><inkml:channelProperty channel="Y" name="resolution" value="1000" units="1/cm"/></inkml:channelProperties></inkml:inkSource></inkml:context><inkml:brush xml:id="br0"><inkml:brushProperty name="width" value="0.05" units="cm"/><inkml:brushProperty name="height" value="0.05" units="cm"/></inkml:brush></inkml:definitions><inkml:trace contextRef="#ctx0" brushRef="#br0">{trace}</inkml:trace></inkml:ink>')
        z.writestr("word/document.xml", f'<w:document {NS}><w:body>{ps}</w:body></w:document>')
def boxes():
    while True:
        def show(h, _):
            if win32gui.IsWindowVisible(h) and win32gui.GetClassName(h) in ("NUIDialog", "#32770"):
                print("box:", win32gui.GetWindowText(h)); win32gui.PostMessage(h, 0x10, 0, 0)
        win32gui.EnumWindows(show, None); time.sleep(0.5)
asked = []; answer = [True]
safety.confirm = lambda q, *a: asked.append(q) or answer[0]
app = wc.DispatchEx("Word.Application"); app.Visible = True; app.DisplayAlerts = 0
time.sleep(5); threading.Thread(target=boxes, daemon=True).start(); time.sleep(7)
def types(doc):
    out = [("shape", s.Type, [g.Type for g in s.GroupItems] if s.Type == 6 else "") for s in doc.Shapes]
    return out + [("inline", s.Type, "contentPart" in s.Range.WordOpenXML) for s in doc.InlineShapes]
def openit(name, runs):
    p = os.path.abspath(name + ".docx"); make(p, runs)
    try: d = app.Documents.Open(p); d.Activate(); print("\n==", name, types(d)); return d
    except Exception as e: print("\n==", name, "WON'T OPEN", str(e)[:200])
for name, runs in {
    "ink": [drawing(I, "wpi", ink()), "", drawing(I, "wpi", ink())] + [drawing(I, "wpi", ink()) for _ in range(30)],
    "inline": [drawing(I, "wpi", ink(), True), "", drawing(G, "wpg", grp(box(0) + box(1)), True)],
    "group": [drawing(G, "wpg", grp(ink(0) + ink(1))), drawing(G, "wpg", grp(ink(0) + box(1))), drawing("wordprocessingShape", "wps", box(0))]}.items():
    d = openit(name, runs)
    if not d: continue
    try:
        d.Shapes.AddTextbox(1, 100, 100, 80, 40).TextFrame.TextRange.Text = "keep me"
        text = d.Content.Text; before = types(d)
        t = time.time(); print(w.quick("no erase all of my drawings not text"), f"{time.time()-t:.1f}s")
        print("after:", types(d), "text same (minus inline marks):", d.Content.Text.replace("/", "").replace("\x01", "") == text.replace("/", "").replace("\x01", ""))
        r = w._read(); print({k: r[k] for k in ("ink", "shapes", "pictures")})
        d.Undo(1); print("one undo restores:", types(d) == before)
        print({k: w._read()[k] for k in ("ink", "shapes", "pictures")})
    except Exception as e: print("FAILED", type(e), str(e)[:300])
print(asked)
d = openit("said_no", [drawing(I, "wpi", ink())]); answer[0] = False; print(w.quick("erase all the drawings"), types(d)); answer[0] = True
w._ask = lambda h, p: print([l for l in p.splitlines() if "pen drawings, " in l]) or {"changes": [{"p": 1, "old": "silver", "new": "gold"}], "erase_drawings": True, "report": "ok"}
print(w.work_in_word("erase ink and say gold"), types(d), d.Content.Text)
print(w.quick("erase all the drawings")); w._ask = lambda h, p: {"changes": [], "erase_drawings": True, "report": "x"}; print(w.work_in_word("erase drawings"))
