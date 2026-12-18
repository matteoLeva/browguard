import tkinter as tk, time, os
root = tk.Tk()
root.overrideredirect(True)
root.attributes("-topmost", True)
sw = root.winfo_screenwidth()
W, H = 340, 64
root.geometry(f"{W}x{H}+{(sw-W)//2}+0")
canvas = tk.Canvas(root, width=W, height=H, bg="black", highlightthickness=0)
canvas.pack()
label = canvas.create_text(W//2, H//2, text="", fill="white",
                           font=("Helvetica", 20, "bold"))
bar = canvas.create_rectangle(20, H-10, 20, H-4, fill="red", width=0)
def tick():
    try:
        frac = float(open("/tmp/browguard_frac").read())
    except Exception:
        frac = 0
    if frac > 0:
        root.deiconify()
        canvas.itemconfig(label, text="👁  GIU LE MANI!" if frac < 1 else "🚨 STOP!")
        canvas.coords(bar, 20, H-10, 20 + (W-40)*min(frac,1), H-4)
    else:
        root.withdraw()
    root.after(80, tick)
tick()
root.mainloop()
