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
(d/"clean é 日本 file.txt").write_text("hello"); time.sleep(1.1)
t("clean unicode, by name", "clean é 日本 file.txt")
t("newest", "latest download")
f=d/"bad file.com"; f.write_bytes(E1); time.sleep(2)
t("virus", str(f)); print("still there:", f.exists())
t("this file = newest")
with zipfile.ZipFile(d/"bad.zip","w") as z: z.writestr("inner.com", E1)
t("virus in zip", "bad.zip")
sub=d/"sub"; sub.mkdir(exist_ok=True); (sub/"a.txt").write_text("a"); (sub/"b.com").write_bytes(E1)
t("folder", str(sub))
t("missing", str(d/"nope.exe")); t("missing name", "nope.exe"); t("outside", "C:/Windows/notepad.exe")
print("raw missing:"); v._run([str(v._defender()),"-Scan","-ScanType","3","-File",str(d/"nope.exe"),"-DisableRemediation"])
# held open with no sharing, containing a virus
l=d/"locked.com"; l.write_bytes(E1)
h=subprocess.Popen(["powershell","-NoProfile","-Command",f"$f=[IO.File]::Open('{l}','Open','Read','None'); Start-Sleep 25"]); time.sleep(4)
t("locked", str(l)); h.kill()
p=d/"denied.com"; p.write_bytes(E1); subprocess.run(["icacls",str(p),"/deny","Everyone:(R)"],capture_output=True)
t("denied", str(p))
subprocess.Popen(["explorer.exe","/select,"+str(f)]); time.sleep(8)
print("selected:", v.selected_files())
threading.Timer(3, lambda: safety.PANIC.set()).start()
a=time.time(); print("panic:", v.check(Path.home()), round(time.time()-a,1)); safety.PANIC.clear()
subprocess.run(["sc","stop","WinDefend"]); subprocess.run(["powershell","-Command","Set-MpPreference -DisableRealtimeMonitoring $true"])
