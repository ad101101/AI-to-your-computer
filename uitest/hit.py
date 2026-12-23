import sys,os,time,tkinter as tk,threading; sys.path.insert(0,os.getcwd())
import ctypes; from ctypes import wintypes; ctypes.windll.shcore.SetProcessDpiAwareness(1)
import screen
r=tk.Tk(); r.geometry("300x200+300+300"); r.attributes("-topmost",True); r.update(); h=ctypes.windll.user32.GetParent(r.winfo_id())
def go():
    u=ctypes.WinDLL("user32"); q=wintypes.RECT(); print("RESULT rect",u.GetWindowRect(wintypes.HWND(h),ctypes.byref(q)),q.left,q.top,q.right,q.bottom)
    u.WindowFromPoint.argtypes,u.WindowFromPoint.restype=[wintypes.POINT],wintypes.HWND
    u.GetAncestor.argtypes,u.GetAncestor.restype=[wintypes.HWND,wintypes.UINT],wintypes.HWND
    w=u.WindowFromPoint(wintypes.POINT(400,420)); print("RESULT hwnd",h,w,u.GetAncestor(w,2))
    print("RESULT on",screen._gone_from([(400,420)],h),"off",screen._gone_from([(5,5)],h))
    r.after(200,lambda:r.geometry("300x200+800+100")); t=time.time(); print("RESULT moving",screen._gone_from([(400,420)],h),round(time.time()-t,2))
    r.after(0,r.destroy)
r.after(500,lambda:threading.Thread(target=go).start()); r.mainloop()
