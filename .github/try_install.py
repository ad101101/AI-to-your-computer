"""Temporary: closing Steward in the middle of the first install must leave no installer running."""
import queue, sys, time
sys.path.insert(0, ".")
import psutil, app
def helpers():
    found = []
    for p in psutil.process_iter(["pid", "cmdline"]):
        line = " ".join(p.info["cmdline"] or [])
        if "install_deps.py" in line or ("uv" in line and "pip install" in line) or "-m pip install" in line:
            found.append(line[-90:])
    return found
q = queue.Queue(); b = app.Behind(q); b.start()
t = time.time()
while time.time() - t < 90 and not helpers(): time.sleep(.05)
time.sleep(float(sys.argv[1]))
print("before closing:", helpers())
b.stop(); time.sleep(3)
left = helpers(); print("after closing:", left)
while not q.empty(): print("  told:", str(q.get())[:140])
sys.exit(bool(left))
