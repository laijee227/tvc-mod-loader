"""In-app HSV picker. No native colour dialog or external resources."""
import colorsys
import tkinter as tk
from tkinter import ttk
from ui import valid,contrast
from layout import units,center_dialog
def hsv_hex(h,s,v):
    return "#"+"".join(f"{round(x*255):02X}" for x in colorsys.hsv_to_rgb((h%360)/360,s/100,v/100))
def hex_hsv(value):
    r,g,b=[int(value[i:i+2],16)/255 for i in (1,3,5)]
    h,s,v=colorsys.rgb_to_hsv(r,g,b)
    return h*360,s*100,v*100
def choose_color(root,palette,initial,title="Choose colour"):
    from PIL import Image,ImageTk
    initial=initial if valid(initial) else "#507AB5"
    win=tk.Toplevel(root);win.title(title);win.transient(root);win.configure(bg=palette["bg"])
    body=ttk.Frame(win,padding=units(win,10));body.pack(fill="both",expand=True)
    ttk.Label(body,text=title,font="TVCModTitle").pack(anchor="w",pady=(0,8))
    h,s,v=hex_hsv(initial);state=[h,s,v];result=[None];updating=[False]
    W,H=units(win,270),units(win,150)
    cv=tk.Canvas(body,width=W,height=H,highlightthickness=0);cv.pack()
    hexvar=tk.StringVar(value=initial.upper())
    sw=tk.Label(body,text=initial,bg=initial,fg=contrast(initial),font="TVCBodyBold",pady=5)
    sw.pack(fill="x",pady=6)
    row=ttk.Frame(body);row.pack(fill="x")
    ttk.Label(row,text="HEX").pack(side="left");ttk.Entry(row,textvariable=hexvar,width=12).pack(side="left",padx=6)
    msg=tk.StringVar();ttk.Label(row,textvariable=msg).pack(side="left")
    hue=tk.DoubleVar(value=h)
    ttk.Label(body,text="Hue").pack(anchor="w")
    hue_scale=ttk.Scale(body,from_=0,to=359.99,variable=hue)
    hue_scale.pack(fill="x")
    rgb=[]
    def redraw():
        # Pillow generates a compact saturation/value surface, no screen sampling.
        base=colorsys.hsv_to_rgb(state[0]/360,1,1)
        horizontal=Image.new("RGB",(W,1))
        horizontal.putdata([tuple(round(255*(1-x/(W-1)+x/(W-1)*c)) for c in base) for x in range(W)])
        from PIL import ImageChops
        vertical=Image.new("L",(1,H));vertical.putdata([round(255*(1-y/(H-1))) for y in range(H)])
        im=ImageChops.multiply(horizontal.resize((W,H)),vertical.resize((W,H)).convert("RGB"))
        cv.image=ImageTk.PhotoImage(im);cv.delete("all");cv.create_image(0,0,image=cv.image,anchor="nw")
        x=state[1]/100*(W-1);y=(1-state[2]/100)*(H-1)
        cv.create_oval(x-5,y-5,x+5,y+5,outline="#000000",width=3)
        cv.create_oval(x-5,y-5,x+5,y+5,outline="#FFFFFF",width=1)
    def sync(redraw_surface=True):
        updating[0]=True
        val=hsv_hex(*state);hexvar.set(val);hue.set(state[0])
        for i,var in enumerate(rgb):var.set(int(val[1+2*i:3+2*i],16))
        sw.configure(text=val,bg=val,fg=contrast(val));msg.set("")
        if redraw_surface:redraw()
        updating[0]=False
    def from_hex(*_):
        if updating[0]:return
        val=hexvar.get()
        if not valid(val):msg.set("Use #RRGGBB");return
        state[:]=hex_hsv(val);sync()
    def from_hue(value):
        if updating[0]:return
        state[0]=float(value);sync()
    def from_rgb(*_):
        if updating[0]:return
        try:val="#"+"".join(f"{max(0,min(255,int(x.get()))):02X}" for x in rgb)
        except (ValueError,tk.TclError):return
        state[:]=hex_hsv(val);sync()
    def click(e):
        state[1]=max(0,min(100,e.x/(W-1)*100));state[2]=max(0,min(100,(1-e.y/(H-1))*100));sync()
    cv.bind("<Button-1>",click);cv.bind("<B1-Motion>",click)
    hue_scale.configure(command=from_hue)
    rr=ttk.Frame(body);rr.pack(fill="x",pady=6)
    for label in "RGB":
        ttk.Label(rr,text=label).pack(side="left",padx=(4,2))
        var=tk.IntVar();rgb.append(var);entry=ttk.Spinbox(rr,from_=0,to=255,width=4,textvariable=var);entry.pack(side="left");var.trace_add("write",from_rgb)
    hexvar.trace_add("write",from_hex)
    actions=ttk.Frame(body);actions.pack(fill="x",pady=(8,0))
    def accept():
        if valid(hexvar.get()):result[0]=hexvar.get().upper();win.destroy()
    ttk.Button(actions,text="Use colour",style="Preference.TButton",command=accept).pack(side="right")
    ttk.Button(actions,text="Cancel",command=win.destroy).pack(side="right",padx=5)
    win.bind("<Escape>",lambda e:win.destroy());win.bind("<Return>",lambda e:accept())
    sync();center_dialog(win,root);win.grab_set();root.wait_window(win);return result[0]
