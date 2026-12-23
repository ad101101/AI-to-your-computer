import subprocess, threading, time, zipfile
from pathlib import Path
import safety, tools, virus_check as v
run0 = v._run
def run(c):
    t=time.time(); r=run0(c); print("   RAW", r[0], round(time.time()-t,1), "s", repr(r[1][-700:])); return r
v._run = run
print(v._powershell("Get-MpComputerStatus | Select AMServiceEnabled,AntivirusEnabled,RealTimeProtectionEnabled,AntivirusSignatureAge,AMRunningMode | Format-List | Out-String"))
print("defender", v._defender(), "age", v._defender_age(), "other", v._other_antivirus())
d = Path.home()/"Downloads"; d.mkdir(exist_ok=True)
E1 = ("X5O!P%@AP[4\\PZX54(P^)7CC)7}$" + "EICAR-STANDARD-" + "ANTIVIRUS-TEST-FILE!$H+H*").encode()
def t(label, path=""):
    a=time.time(); print("==", label, "->", tools.run_tool("check_for_viruses", {"path": path}), round(time.time()-a,1), "s", flush=True)
(d/"clean.txt").write_text("hello"); t("clean", "clean.txt")
f=d/"bad.com"; f.write_bytes(E1)
with zipfile.ZipFile(d/"bad.zip","w") as z: z.writestr("inner.com", E1)
t("zip","bad.zip")
sub=d/"sub"; sub.mkdir(exist_ok=True); (sub/"a.txt").write_text("a"); (sub/"b b.com").write_bytes(E1)
t("folder", str(sub)); t("downloads", str(d))
(sub/"b b.com").unlink(); t("clean folder", str(sub))
l=sub/"locked.com"; l.write_bytes(E1)
h=subprocess.Popen(["powershell","-NoProfile","-Command",f"$f=[IO.File]::Open('{l}','Open','Read','None'); Start-Sleep 25"]); time.sleep(4)
t("locked", str(l)); t("folder with locked", str(sub)); h.kill()
subprocess.Popen(f'explorer.exe /select,"{f}"'); time.sleep(8)
print("windows:", v._powershell("(New-Object -ComObject Shell.Application).Windows() | % { $_.LocationURL }"))
print("selected:", v.selected_files()); t("this file")
