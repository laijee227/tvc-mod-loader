"""Themed application dialogs; native OS file pickers remain native."""
import tkinter as tk
from tkinter import ttk
from ui import palette_for
from layout import units,center_dialog,wrap_label
class Dialogs:
    def __init__(self,root,settings):
        self.root=root;self.settings=settings
    def _ask(self,title,message,buttons,parent=None,entry=False):
        parent=parent or self.root
        win=tk.Toplevel(parent);win.title(title);win.transient(parent)
        win.configure(bg=palette_for(self.settings)["bg"])
        win.resizable(True,True)
        body=ttk.Frame(win,padding=units(win,12));body.pack(fill="both",expand=True)
        ttk.Label(body,text=title,font="TVCModTitle",wraplength=units(win,360)).pack(anchor="w",pady=(0,8))
        text=str(message)
        if len(text)>600 or text.count("\n")>7:
            area=ttk.Frame(body);area.pack(fill="both",expand=True)
            widget=tk.Text(area,height=12,width=40,wrap="word",font="TVCBody",relief="flat",background=palette_for(self.settings)["panel"],foreground=palette_for(self.settings)["panel_text"])
            bar=ttk.Scrollbar(area,command=widget.yview);bar.pack(side="right",fill="y")
            widget.configure(yscrollcommand=bar.set);widget.pack(fill="both",expand=True);widget.insert("1.0",text);widget.configure(state="disabled")
        else:ttk.Label(body,text=text,wraplength=units(win,360),justify="left").pack(anchor="w",fill="x")
        value=tk.StringVar()
        field=None
        if entry:
            field=ttk.Entry(body,textvariable=value);field.pack(fill="x",pady=10)
        result=[None];previous=parent.grab_current()
        def finish(v):
            result[0]=value.get() if entry and v else v
            win.destroy()
        actions=ttk.Frame(body);actions.pack(fill="x",pady=(16,0))
        for label,v in reversed(buttons):ttk.Button(actions,text=label,style="Primary.TButton" if v else "TButton",command=lambda v=v:finish(v)).pack(side="right",padx=(units(win,4),0))
        win.protocol("WM_DELETE_WINDOW",lambda:finish(None));win.bind("<Escape>",lambda e:finish(None))
        if entry:win.bind("<Return>",lambda e:finish(True))
        center_dialog(win,parent)
        win.grab_set()
        if field:field.focus_set()
        parent.wait_window(win)
        if previous and previous.winfo_exists():previous.grab_set()
        return result[0]
    def askyesno(self,title,message,parent=None):return bool(self._ask(title,message,[("Yes",True),("No",False)],parent))
    def showinfo(self,title,message,parent=None):self._ask(title,message,[("OK",True)],parent)
    showwarning=showinfo
    showerror=showinfo
    def askstring(self,title,message,parent=None):return self._ask(title,message,[("OK",True),("Cancel",None)],parent,True)
