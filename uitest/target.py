import tkinter as tk, ctypes, os, sys
if os.name=="nt": ctypes.windll.shcore.SetProcessDpiAwareness(1)
r=tk.Tk(); r.title("Target app"); W,H=r.winfo_screenwidth(),r.winfo_screenheight()
r.configure(bg="white"); r.geometry(f"{W-20}x{H-120}+0+0")
log=open("uitest/target.log","w",buffering=1)
e=tk.Entry(r,font=("Arial",20)); e.place(x=100,y=100)
r.bind("<Button-1>",lambda v:log.write(f"click {v.x_root},{v.y_root}\n"))
def poll():
    log.write(f"entry={e.get()!r}\n"); r.after(1000,poll)
poll()
r.after(120000,r.destroy)
r.mainloop()
