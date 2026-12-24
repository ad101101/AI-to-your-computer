import sys, time, tkinter as tk
log = open(sys.argv[1], "a", buffering=1)
def note(*a): log.write(" ".join(map(str, a)) + "\n")
r = tk.Tk(); r.title("Roblox"); r.geometry("900x600+40+40"); r.configure(bg="#b5651d")
down = {}
def press(e):
    if e.keysym not in down: down[e.keysym] = time.time(); note("down", e.keysym, e.keycode)
def release(e):
    if e.keysym in down: note("up", e.keysym, round(time.time() - down.pop(e.keysym), 1))
    if e.keysym == "e": sell()
r.bind("<KeyPress>", press); r.bind("<KeyRelease>", release)
def button(parent, text, x, y, w=220, h=80, bg="#6c3", size=20):
    b = tk.Label(parent, text=text, bg=bg, fg="white", font=("Arial", size, "bold")); b.place(x=x, y=y, width=w, height=h)
    b.bind("<Button-1>", lambda e: note("click", text.replace("\n", " "))); return b
button(r, "799 /\nMONTH", 20, 380); button(r, "WATCH AD", 20, 490, bg="#39f"); button(r, "Serve", 620, 480)
def sell():
    f = tk.Frame(r, bg="#222"); f.place(x=250, y=150, width=420, height=260)
    tk.Label(f, text="Buy Item", bg="#222", fg="white", font=("Arial", 18)).place(x=20, y=15)
    tk.Label(f, text="Would you like to buy VIP for 799?", bg="#222", fg="white", font=("Arial", 13)).place(x=20, y=90)
    x = button(f, "X", 370, 10, 40, 40, "#222", 14); x.bind("<Button-1>", lambda e: (note("click X"), f.destroy()))
    button(f, "Buy", 40, 180, 340, 60, "#36f", 18)
r.mainloop()
