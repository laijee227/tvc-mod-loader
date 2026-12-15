"""Shared responsive layout and spacing rules for the application."""
import tkinter as tk
from tkinter import ttk

def units(widget,amount):
    # UI geometry is in physical pixels, not Tk font points.
    return max(1,round(amount*float(widget.tk.call("tk","scaling"))/(96/72)))

def flow_positions(width,sizes,gap):
    rows=[];row=[];used=0
    for i,size in enumerate(sizes):
        if row and used+gap+size>width:
            rows.append(row);row=[];used=0
        used+=(gap if row else 0)+size;row.append(i)
    if row:rows.append(row)
    return rows

class FlowRow(ttk.Frame):
    """Retain existing controls, reflow into rows without hiding any action."""
    def __init__(self,parent,**kw):
        super().__init__(parent,**kw)
        self.items=[];self.job=None;self.signature=None
        self.bind("<Configure>",self.schedule,add="+")
    def adopt(self):
        if self.items:return
        self.items=list(self.pack_slaves())
        for c in self.items:
            if isinstance(c,ttk.Button):c.configure(width=0)
        for child in self.items:child.pack_forget()
        self.schedule()
    def schedule(self,event=None):
        if self.job is None:self.job=self.after_idle(self.fit)
    def fit(self):
        self.job=None
        if not self.items or not self.winfo_exists():return
        width=self.winfo_width()
        if width<20:width=max(300,self.master.winfo_width())
        gap=units(self,4)
        # A single child may shrink; labels with a long string wrap to the row.
        for child in self.items:
            if isinstance(child,ttk.Label) and not int(child.cget("width") or 0):
                child.configure(wraplength=max(80,width-2*gap))
        sizes=[min(max(1,c.winfo_reqwidth()),max(1,width-gap)) for c in self.items]
        rows=flow_positions(width,sizes,gap)
        sig=(width,tuple(sizes),tuple(tuple(r) for r in rows))
        if sig==self.signature:return
        self.signature=sig
        for i,c in enumerate(self.items):
            c.place_forget()
        height=0
        for row in rows:
            h=max(self.items[i].winfo_reqheight() for i in row)
            x=0
            for i in row:
                c=self.items[i];c.place(x=x,y=height,width=sizes[i],height=h);x+=sizes[i]+gap
            height+=h+gap
        self.configure(height=max(1,height-gap))

def wrap_label(label):
    def fit(event=None):
        if label.winfo_width()>20:
            width=label.winfo_width()-4
            if int(label.cget("wraplength") or 0)!=width:label.configure(wraplength=width)
    label.bind("<Configure>",fit,add="+")
    return fit

def center_dialog(win,parent,min_width=320):
    win.update_idletasks()
    width=max(units(win,min_width),win.winfo_reqwidth())
    height=win.winfo_reqheight()
    width=min(width,win.winfo_screenwidth()-units(win,40))
    height=min(height,win.winfo_screenheight()-units(win,80))
    x=max(0,parent.winfo_rootx()+(parent.winfo_width()-width)//2)
    y=max(0,parent.winfo_rooty()+(parent.winfo_height()-height)//2)
    win.geometry(f"{width}x{height}+{min(x,max(0,win.winfo_screenwidth()-width))}+{min(y,max(0,win.winfo_screenheight()-height))}")

def fit_text(text,font,width):
    text=" ".join(str(text).split())
    if font.measure(text)<=width:return text
    if font.measure("…")>width:return ""
    lo,hi=0,len(text)
    while lo<hi:
        mid=(lo+hi+1)//2
        if font.measure(text[:mid]+"…")<=width:lo=mid
        else:hi=mid-1
    return text[:lo].rstrip()+"…"

def compact_count(value):
    if value is None:return "—"
    try:n=int(value)
    except (TypeError,ValueError):return "—"
    if n<1000:return str(n)
    for factor,suffix in ((1000000000,"B"),(1000000,"M"),(1000,"K")):
        if n>=factor:return f"{n/factor:.1f}".rstrip("0").rstrip(".")+suffix

def download_group(status):
    if status in {"Queued","Downloading","Importing"}:return "active"
    if status.startswith(("Imported","Updated","Update retained")):return "completed"
    return "attention"

class HoverText:
    """Delayed, theme-aware help without modal grabs."""
    def __init__(self,widget,text,palette):
        self.widget=widget;self.text=text;self.palette=palette
        self.job=None;self.window=None;self.key=None;self.xy=(0,0)
        widget.bind("<Motion>",self.motion,add="+")
        for ev in ("<Leave>","<ButtonPress>","<Destroy>"):
            widget.bind(ev,self.hide,add="+")
    def motion(self,event):
        key,content=self.text(event)
        self.xy=(event.x_root,event.y_root)
        if key==self.key:return
        self.hide();self.key=key
        if content:self.job=self.widget.after(600,lambda:self.show(content))
    def hide(self,event=None):
        if self.job is not None:
            try:self.widget.after_cancel(self.job)
            except tk.TclError:pass
            self.job=None
        if self.window is not None:
            try:self.window.destroy()
            except tk.TclError:pass
            self.window=None
        self.key=None
    def show(self,content):
        self.job=None
        if not self.widget.winfo_ismapped():return
        p=self.palette();win=tk.Toplevel(self.widget);self.window=win
        win.overrideredirect(True);win.configure(background=p["border"])
        label=tk.Label(win,text=content,justify="left",anchor="w",font="TVCBody",background=p["panel"],foreground=p["panel_text"],wraplength=units(win,310),padx=units(win,8),pady=units(win,6))
        label.pack(padx=1,pady=1);win.update_idletasks()
        x=min(self.xy[0]+units(win,12),win.winfo_screenwidth()-win.winfo_reqwidth()-8)
        y=min(self.xy[1]+units(win,18),win.winfo_screenheight()-win.winfo_reqheight()-8)
        win.geometry(f"+{max(0,x)}+{max(0,y)}")
