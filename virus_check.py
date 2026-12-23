"""
Checks a file or folder for viruses, with the antivirus that's already on the computer.

Windows: Microsoft Defender, which comes with Windows. Mac and Linux: ClamAV, if it's installed (it's free).
The check happens on this computer: the file isn't opened, changed, deleted or sent anywhere.
Steward only says "nothing found" when the antivirus really finished. If it couldn't, he says so.
"""
import os
import platform
import re
import shutil
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path

import safety

SYSTEM = platform.system()
MAX_MINUTES = 10  # a huge folder could take hours, and Steward can't do anything else meanwhile
UNFINISHED = {".crdownload", ".part", ".partial", ".download", ".opdownload", ".tmp"}  # still downloading

# steward.py points this at Steward's voice, so he can say that a check takes a while.
say = print


class Problem(Exception):
    """Why it couldn't be checked, in plain words."""


# ------------------------------------------------------- which file is meant ---

def newest_download():
    """The file that was downloaded last, or None."""
    folder = Path.home() / "Downloads"
    best = None
    for f in folder.iterdir() if folder.is_dir() else ():
        try:
            if f.name.startswith(".") or f.name.lower() == "desktop.ini" or f.suffix.lower() in UNFINISHED or not f.is_file():
                continue
            info = f.stat()
        except OSError:
            continue  # it was moved or deleted just now
        # Windows keeps the date inside a zip as "modified", so there "created" says when it arrived.
        when = max(info.st_mtime, getattr(info, "st_birthtime", 0), info.st_ctime)
        if best is None or when > best[0]:
            best = (when, f)
    return best and best[1]


def selected_files():
    """What's selected in the open File Explorer windows (Windows only)."""
    if SYSTEM != "Windows":
        return []
    out = _powershell("foreach ($w in (New-Object -ComObject Shell.Application).Windows()) "
                      "{ try { $w.Document.SelectedItems() | ForEach-Object { $_.Path } } catch {} }")
    paths = [Path(line.strip()) for line in out.splitlines() if line.strip()]
    return [p for p in dict.fromkeys(paths) if p.exists()]


def by_name(name: str):
    """Files with exactly this name in the places people keep them."""
    home = Path.home()
    folders = [home / "Downloads", home / "Desktop", home / "Documents",
               home / "OneDrive" / "Desktop", home / "OneDrive" / "Documents"]
    return [f / name for f in folders if (f / name).exists()]


# ------------------------------------------------------------ the check itself ---

def _powershell(command: str) -> str:
    try:
        return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                               "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + command],
                              capture_output=True, encoding="utf-8-sig", errors="replace", timeout=20,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _run(command: list):
    """Run the antivirus. Returns (exit code, what it printed). The panic stop ends it at once."""
    end = time.monotonic() + MAX_MINUTES * 60
    with tempfile.TemporaryFile() as out:
        try:
            p = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as e:
            raise Problem(f"The antivirus wouldn't start ({e}).") from None
        try:
            while p.poll() is None:
                if safety.PANIC.is_set():
                    raise Problem("The check was stopped before it finished.")
                if time.monotonic() > end:
                    raise Problem(f"The check was stopped because it took more than {MAX_MINUTES} minutes. "
                                  "Try a smaller folder or one file.")
                time.sleep(0.1)
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()
        out.seek(0)
        return p.returncode, out.read().replace(b"\0", b"").decode("utf-8", errors="replace")


def _defender():
    """The newest copy of Defender's own command, or None."""
    platforms = Path(os.environ.get("ProgramData", "C:/ProgramData")) / "Microsoft/Windows Defender/Platform"
    try:
        copies = [f / "MpCmdRun.exe" for f in platforms.iterdir() if (f / "MpCmdRun.exe").is_file()]
    except OSError:
        copies = []
    if copies:
        return max(copies, key=lambda c: [int(n) for n in re.findall(r"\d+", c.parent.name)])
    program_files = os.environ.get("ProgramW6432") or os.environ.get("ProgramFiles") or "C:/Program Files"
    usual = Path(program_files) / "Windows Defender" / "MpCmdRun.exe"
    return usual if usual.is_file() else None


def _scan_with_defender(path: Path):
    program = _defender()
    if program is None:
        raise Problem("Microsoft Defender isn't on this computer." + _other_antivirus())
    # -DisableRemediation: only look and tell. Without it Defender could delete the file by itself.
    code, text = _run([str(program), "-Scan", "-ScanType", "3", "-File", str(path), "-DisableRemediation"])
    threats, name = [], ""
    for line in text.splitlines():
        m = re.match(r"\s*(Threat|file)\s*:\s*(\S.*?)\s*$", line)
        if m and m.group(1) == "Threat":
            name = m.group(2)
        elif m and name:
            threats.append((name, m.group(2).split("->")[0]))  # "bad.zip->inner.exe" is inside bad.zip
    if threats or name:
        return threats or [(name, str(path))]
    if code == 0 and "found no threats" in text:
        return []
    if "was skipped" in text:  # Defender calls this a success too
        raise Problem("Microsoft Defender skipped it, most likely because another program is using it. "
                      "Close that program and ask again.")
    # Defender uses the same code for "found something" and "something went wrong".
    print(f"  [virus check] Defender ended with code {code}: {text.strip()[-600:]}")
    raise Problem("Microsoft Defender couldn't finish the check, so it's not known if this is safe." + _other_antivirus())


def _other_names() -> list:
    """The antivirus programs on this Windows computer, apart from Defender."""
    names = [n.strip() for n in _powershell(
        "Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct -ErrorAction SilentlyContinue "
        "| ForEach-Object { $_.displayName }").splitlines()]
    return [n for n in dict.fromkeys(names) if n and "defender" not in n.lower()]


def _other_antivirus() -> str:
    """Another antivirus (Norton, McAfee...) switches Defender off. That one has to do the check then."""
    names = _other_names()
    if names:
        return (f" {names[0]} is installed, and usually switches Defender off. The user can right-click the file "
                f"and choose to scan it with {names[0]}.")
    return " The user can open the Windows Security app to see if virus protection is on."


def _defender_age():
    """How many days old Defender's list of known viruses is, or None if it won't say."""
    age = _powershell("(Get-MpComputerStatus -ErrorAction SilentlyContinue).AntivirusSignatureAge").strip()
    return int(age) if age.isdigit() else None


def _clamav():
    """ClamAV's command, or None."""
    return shutil.which("clamscan") or next(
        (p for p in ("/opt/homebrew/bin/clamscan", "/usr/local/bin/clamscan") if os.path.exists(p)), None)


def available() -> bool:
    """Is there an antivirus here that Steward can use? He only offers to check files when there is."""
    if SYSTEM == "Windows":
        return _defender() is not None and not _other_names()  # another antivirus usually switches Defender off
    return _clamav() is not None


def _scan_with_clamav(path: Path):
    program = _clamav()
    if program is None:
        how = "brew install clamav" if SYSTEM == "Darwin" else "sudo apt install clamav"
        raise Problem("There's no antivirus here that I can use. The free ClamAV works: the user can install it "
                      f"in a terminal with '{how}'.")
    # Without --alert-exceeds-max it calls a file that's too big to check "OK".
    code, text = _run([program, "--recursive", "--infected", "--no-summary", "--alert-exceeds-max=yes", str(path)])
    threats = [(name, file) for file, name in re.findall(r"^(.+): (\S+) FOUND\s*$", text, re.M)]
    real = [t for t in threats if not t[0].startswith("Heuristics.Limits.Exceeded")]
    if real:
        return real
    if threats:
        raise Problem("Nothing was found, but some of it is too big for ClamAV to check, so it's not known if it's safe.")
    if code == 0:
        return []
    print(f"  [virus check] ClamAV ended with code {code}: {text.strip()[-600:]}")
    raise Problem("ClamAV couldn't finish the check, so it's not known if this is safe. "
                  "If it was only just installed, it may still need its list of viruses: run 'freshclam' once.")


def _is_locked_zip(path: Path) -> bool:
    """No antivirus can look inside a zip with a password."""
    try:
        with zipfile.ZipFile(path) as z:
            return any(i.flag_bits & 1 for i in z.infolist())
    except (OSError, ValueError, NotImplementedError, zipfile.BadZipFile):
        return False


def check(path: Path) -> str:
    """Check a file or folder, and say what was found."""
    what = "folder" if path.is_dir() else "file"
    if what == "folder":
        say("I'm checking that folder now, sir. It can take a few minutes.")
    try:
        threats = (_scan_with_defender if SYSTEM == "Windows" else _scan_with_clamav)(path)
    except Problem as e:
        return f"NOT CHECKED: {path.name}. {e} Don't tell the user it's safe."
    if threats:
        files = list(dict.fromkeys(file for _, file in threats))
        found = "; ".join(f"{file} has {', '.join(dict.fromkeys(n for n, f in threats if f == file))}" for file in files[:5])
        more = f"; and {len(files) - 5} more files" if len(files) > 5 else ""
        return (f"VIRUS WARNING in the {what} {path.name}: {found}{more}. Nothing was changed or deleted. Tell the user not to "
                "open what was found, and offer to move it to the recycle bin (only those files, never the whole folder).")
    text = f"No known virus found in the {what} {path.name}. "
    if what == "file" and _is_locked_zip(path):
        text += ("But it's a zip with a password, so the antivirus can't see inside: tell the user to check the files again "
                 "after unpacking, before opening them. ")
    if what == "folder":
        text += "Files that another program was using, and zips with a password, can't be checked: mention that briefly. "
    age = _defender_age() if SYSTEM == "Windows" else None
    if age is not None and age > 7:
        text += f"But Defender's list of known viruses is {age} days old: suggest running Windows Update and checking again. "
    return text + f"Say which {what} you checked, and that a very new virus can still be missed if they don't trust where it came from."
