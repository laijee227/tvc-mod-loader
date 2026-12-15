"""Coordinated application palettes with contrast-aware custom colours."""
import re
from tkinter import ttk
BASE={
"Dark":("#141820","#202631","#507AB5"),
"Graphite":("#181818","#282828","#777777"),
"Midnight":("#0D1324","#17203A","#627DD0"),
"Crimson":("#1C1418","#302126","#C34F61"),
"Emerald":("#101D19","#1C3029","#389A73"),
"Amber":("#201A13","#30271B","#C28C40"),
"Amethyst":("#191522","#2B2238","#9773C6"),
"Light":("#E8EBF0","#FFFFFF","#366AB0"),
}
def valid(value):
    return isinstance(value,str) and re.fullmatch(r"#[0-9a-fA-F]{6}",value) is not None
def luminance(c):
    rgb=[int(c[i:i+2],16)/255 for i in (1,3,5)]
    r,g,b=[x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4 for x in rgb]
    return .2126*r+.7152*g+.0722*b
def contrast(c):
    return "#000000" if luminance(c)>.179 else "#FFFFFF"
def mix(a,b,t):
    return "#"+"".join(f"{round(int(a[i:i+2],16)*(1-t)+int(b[i:i+2],16)*t):02x}" for i in (1,3,5))
def readable_hue(hue,bg):
    # Move towards the appropriate contrast endpoint until readable.
    for i in range(21):
        c=mix(hue,contrast(bg),i/20)
        a,b=sorted((luminance(c),luminance(bg)))
        if (b+.05)/(a+.05)>=4.5:return c
    return contrast(bg)
def build(bg,panel,accent):
    if not all(map(valid,(bg,panel,accent))):raise ValueError("Use six-digit HEX colours, e.g. #507AB5")
    text=contrast(bg);pt=contrast(panel)
    return dict(bg=bg,panel=panel,accent=accent,text=text,panel_text=pt,accent_text=contrast(accent),border=mix(panel,pt,.30),heading=mix(panel,pt,.09),link=pt,muted=text)
PALETTES={name:build(*colors) for name,colors in BASE.items()}
THEMES=tuple(BASE)+("Custom",)
def palette_for(settings):
    name=settings.get("theme","Dark")
    if name=="Custom":
        c=settings.get("custom_colors",{})
        if isinstance(c,dict) and all(valid(c.get(k)) for k in ("bg","panel","accent")):
            return build(c["bg"],c["panel"],c["accent"])
    return PALETTES.get(name,PALETTES["Dark"])
def dark(root,name="Dark",palette=None):
    p=palette or PALETTES.get(name,PALETTES["Dark"]);bg,panel,text,accent=p["bg"],p["panel"],p["text"],p["accent"];pt=p["panel_text"];at=p["accent_text"]
    root.configure(bg=bg)
    root.option_add("*Background",bg);root.option_add("*Foreground",text)
    root.option_add("*Entry.background",panel);root.option_add("*Entry.foreground",pt)
    root.option_add("*Entry.insertBackground",pt)
    root.option_add("*TCombobox*Listbox.background",panel);root.option_add("*TCombobox*Listbox.foreground",pt)
    root.option_add("*TCombobox*Listbox.selectBackground",accent);root.option_add("*TCombobox*Listbox.selectForeground",at)
    style=ttk.Style(root);style.theme_use("clam")
    style.configure(".",background=bg,foreground=text,fieldbackground=panel,troughcolor=bg,bordercolor=p["border"],lightcolor=panel,darkcolor=panel)
    style.configure("TButton",background=panel,foreground=pt,padding=(8,5),relief="flat",borderwidth=1,bordercolor=mix(panel,pt,.16))
    style.map("TButton",background=[("disabled",bg),("pressed",mix(panel,accent,.32)),("active",mix(panel,accent,.16))],foreground=[("disabled",mix(bg,text,.55)),("active",contrast(mix(panel,accent,.16)))])
    style.configure("Muted.TLabel",background=bg,foreground=readable_hue(mix(bg,text,.65),bg))
    style.configure("Primary.TButton",background=accent,foreground=at,bordercolor=accent)
    style.map("Primary.TButton",background=[("disabled",bg),("active",mix(accent,at,.12))],foreground=[("disabled",mix(bg,text,.55)),("active",contrast(mix(accent,at,.12)))])
    style.configure("TLabelframe",background=bg,bordercolor=p["border"],relief="solid",borderwidth=1)
    style.configure("TLabelframe.Label",background=bg,foreground=text)
    style.configure("TSpinbox",fieldbackground=panel,background=panel,foreground=pt,arrowcolor=pt)
    style.configure("TScale",background=accent,troughcolor=panel)
    style.configure("TPanedwindow",background=bg)
    style.configure("Sash",sashthickness=6)
    style.configure("Active.TVCNav.TButton",background=accent,foreground=at)
    style.map("Active.TVCNav.TButton",background=[("active",accent)],foreground=[("active",at)])
    footer=mix(bg,"#000000",.20)
    pref_footer=mix(bg,accent,.12)
    style.configure("PreferenceFooter.TFrame",background=pref_footer)
    style.configure("PreferenceFooter.TLabel",background=pref_footer,foreground=contrast(pref_footer))
    style.configure("Preference.TButton",background=accent,foreground=at,padding=(13,7),bordercolor=accent)
    style.map("Preference.TButton",background=[("active",mix(accent,at,.12)),("disabled",bg)],foreground=[("active",contrast(mix(accent,at,.12))),("disabled",text)])
    style.configure("Operation.Horizontal.TProgressbar",background=accent,troughcolor=mix(footer,contrast(footer),.18),bordercolor=footer,lightcolor=accent,darkcolor=accent,thickness=7)
    style.configure("StatusFooter.TFrame",background=footer)
    style.configure("StatusFooter.TLabel",background=footer,foreground=contrast(footer))
    style.configure("Stat.TFrame",background=panel)
    style.configure("Stat.TLabel",background=panel,foreground=pt)
    style.configure("StatNumber.TLabel",background=panel,foreground=pt)
    style.configure("Imported.StatNumber.TLabel",background=panel,foreground=readable_hue("#60A5FA",panel))
    style.configure("Enabled.StatNumber.TLabel",background=panel,foreground=readable_hue("#36C98A",panel))
    style.configure("Treeview",background=panel,fieldbackground=panel,foreground=pt,rowheight=30,borderwidth=1,relief="solid")
    style.configure("Treeview.Heading",background=p["heading"],foreground=contrast(p["heading"]))
    style.map("Treeview",background=[("selected",accent)],foreground=[("selected",at)])
    style.configure("TEntry",fieldbackground=panel,foreground=pt,insertcolor=pt)
    style.configure("TCombobox",fieldbackground=panel,background=panel,foreground=pt,arrowcolor=pt)
    style.map("TCombobox",fieldbackground=[("readonly",panel)],foreground=[("readonly",pt)],selectbackground=[("readonly",panel)],selectforeground=[("readonly",pt)])
    style.configure("TNotebook",background=bg);style.configure("TNotebook.Tab",background=panel,foreground=pt,padding=(12,6))
    style.map("TNotebook.Tab",background=[("selected",accent)],foreground=[("selected",at)])
    for orient in ("Horizontal","Vertical"):
        style.configure(orient+".TProgressbar",background=accent,troughcolor=panel,bordercolor=p["border"],lightcolor=accent,darkcolor=accent)
        style.configure(orient+".TScrollbar",background=p["heading"],troughcolor=bg,arrowcolor=pt)
