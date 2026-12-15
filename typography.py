"""Local font loading and typography presets; never install system-wide fonts."""
import os
from pathlib import Path
import tkinter.font as tkfont
from tkinter import ttk
PRESETS={
    "Original":("Segoe UI","Segoe UI","Segoe UI","Segoe UI"),
    "Signature mix":("Unbounded","Michroma","Sora","Exo 2"),
    "Unbounded / Exo 2":("Unbounded","Exo 2","Exo 2","Exo 2"),
    "Michroma / Sora":("Michroma","Sora","Sora","Sora"),
    "Unbounded / Sora":("Unbounded","Sora","Sora","Sora"),
    "Space Grotesk":("Space Grotesk",)*4,
    "Oxanium / Exo 2":("Oxanium","Oxanium","Exo 2","Exo 2"),
    "Chakra Petch / Exo 2":("Chakra Petch","Chakra Petch","Exo 2","Exo 2"),
    "Tomorrow / Sora":("Tomorrow","Tomorrow","Sora","Sora"),
    "Geologica":("Geologica",)*4,
    "Exo 2":("Exo 2",)*4,
    "Sora":("Sora",)*4,
}
ROLES={"TVCHeading":(0,17,"bold"),"TVCModTitle":(0,13,"bold"),"TVCNav":(1,10,"normal"),"TVCBody":(2,10,"normal"),"TVCBodyBold":(2,10,"bold"),"TVCBodyItalic":(2,10,"normal"),"TVCData":(3,10,"normal"),"TVCDataBold":(3,10,"bold"),"TVCSection":(1,9,"bold")}
def load_local_fonts(folder):
    if os.name!="nt":return 0
    import ctypes
    add=ctypes.windll.gdi32.AddFontResourceExW
    add.argtypes=[ctypes.c_wchar_p,ctypes.c_uint,ctypes.c_void_p];add.restype=ctypes.c_int
    return sum(add(str(p),0x10,None)>0 for p in Path(folder).glob("*/*.ttf"))
def actual_family(root,family):
    f=tkfont.Font(root=root,family=family,size=10)
    return f.actual("family")
def normalize_scale(value):
    return max(85,min(135,value)) if type(value) is int else 110
def apply_fonts(root,preset,scale=110):
    scale=normalize_scale(scale)
    names=PRESETS.get(preset,PRESETS["Original"])
    missing={family for family in set(names) if actual_family(root,family).casefold()!=family.casefold()}
    if not hasattr(root,"_tvc_fonts"):root._tvc_fonts={}
    for role,(index,size,weight) in ROLES.items():
        family=names[index] if names[index] not in missing else "Segoe UI"
        if role=="TVCHeading" and family in {"Unbounded","Michroma"}:size=15
        opts={"family":family,"size":max(8,round(size*scale/100)),"weight":weight,"slant":"italic" if role=="TVCBodyItalic" else "roman"}
        if role in root._tvc_fonts:root._tvc_fonts[role].configure(**opts)
        else:root._tvc_fonts[role]=tkfont.Font(root=root,name=role,**opts)
    style=ttk.Style(root)
    style.configure(".",font="TVCBody")
    for key in ("TButton","TCheckbutton","TRadiobutton","TCombobox","TEntry","TNotebook.Tab","TLabelframe.Label"):style.configure(key,font="TVCBody")
    style.configure("TVCNav.TButton",font="TVCNav")
    from layout import units
    line=root._tvc_fonts["TVCData"].metrics("linespace")
    pad=(units(root,7),units(root,4))
    for name in ("TButton","Primary.TButton","Preference.TButton","TVCNav.TButton","Active.TVCNav.TButton","TEntry","TCombobox","TSpinbox"):
        style.configure(name,padding=pad)
    style.configure("TButton",width=0)
    style.configure("Primary.TButton",font="TVCBodyBold",width=0)
    style.configure("Preference.TButton",font="TVCBodyBold")
    style.configure("TLabelframe.Label",font="TVCBodyBold")
    style.configure("Treeview",font="TVCData",rowheight=max(units(root,30),line+units(root,10)))
    style.configure("Treeview.Heading",font="TVCDataBold")
    style.configure("Catalog.Treeview",font="TVCData",rowheight=max(60,line+units(root,10)))
    style.configure("Catalog.Treeview.Heading",font="TVCDataBold")
    root.option_add("*Font","TVCBody")
    root.option_add("*TCombobox*Listbox.font","TVCBody")
    return missing
