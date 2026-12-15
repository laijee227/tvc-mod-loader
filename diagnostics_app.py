"""Independent local diagnostics viewer; never modifies the manager or game."""
import argparse,json,os,sys
from pathlib import Path
from local_diagnostics import snapshot,redacted_report

def main():
    from dpi import enable_dpi_awareness
    enable_dpi_awareness()
    from manager import DATA,VERSION
    parser=argparse.ArgumentParser()
    parser.add_argument("--self-test",type=Path)
    args=parser.parse_args()
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    from ui import dark
    from typography import apply_fonts
    root=tk.Tk();root.title("TvC Diagnostics "+VERSION)
    dark(root);apply_fonts(root,"Original",100)
    from layout import units
    root.geometry(f"{min(units(root,920),root.winfo_screenwidth()-50)}x{min(units(root,650),root.winfo_screenheight()-100)}")
    root.minsize(min(units(root,650),root.winfo_screenwidth()-50),min(units(root,420),root.winfo_screenheight()-100))
    body=ttk.Frame(root,padding=units(root,12));body.pack(fill="both",expand=True)
    ttk.Label(body,text="TvC Diagnostics",font="TVCHeading").pack(anchor="w")
    ttk.Label(body,text="Local only • Read-only inspection • No external telemetry",style="Muted.TLabel").pack(anchor="w",pady=(4,10))
    actions=ttk.Frame(body);actions.pack(fill="x",pady=(0,8))
    tabs=ttk.Notebook(body);tabs.pack(fill="both",expand=True)
    status={}
    def table(title,columns):
        page=ttk.Frame(tabs,padding=8);tabs.add(page,text=title)
        tree=ttk.Treeview(page,columns=tuple(k for k,_,_ in columns),show="headings")
        for k,label,width in columns:tree.heading(k,text=label);tree.column(k,width=units(root,width),minwidth=60)
        sb=ttk.Scrollbar(page,command=tree.yview);sb.pack(side="right",fill="y");tree.configure(yscrollcommand=sb.set)
        hb=ttk.Scrollbar(page,orient="horizontal",command=tree.xview);hb.pack(side="bottom",fill="x");tree.configure(xscrollcommand=hb.set)
        tree.pack(fill="both",expand=True)
        return tree
    overview=table("Overview",[("name","Component",220),("value","Status",430)])
    locations=table("Infrastructure",[("name","Location",145),("state","Availability",100),("path","Local path",500)])
    activity=table("Events",[("utc","Time (UTC)",220),("operation","Operation",160),("outcome","Result",100),("duration","Duration (ms)",115)])
    def refresh():
        status.clear();status.update(snapshot(DATA,Path(sys.executable).parent if getattr(sys,"frozen",False) else None))
        for t in (overview,locations,activity):t.delete(*t.get_children())
        for label,key in (("Build","version"),("Release channel","channel"),("Local recording","local_recording"),("Game detected","game_detected"),("Archive engine","archive_engine"),("Imported mods","installed_packs"),("Enabled mods","enabled_packs"),("Files in deployment manifest","manifest_files")):
            value=status[key]
            overview.insert("","end",values=(label,("Yes" if value else "No") if isinstance(value,bool) else value))
        for label,value in status["downloads"].items():overview.insert("","end",values=("Downloads: "+label,value))
        for i,(label,value) in enumerate(status["locations"].items()):locations.insert("","end",iid=str(i),values=(label,"Present" if value["exists"] else "Not found",value["path"]))
        for r in reversed(status["events"]):activity.insert("","end",values=(r["utc"],r["operation"],r["outcome"],r.get("duration_ms","")))
    def export():
        target=filedialog.asksaveasfilename(parent=root,defaultextension=".json",initialfile="TVC-diagnostics.json",filetypes=[("JSON report","*.json")])
        if target:
            refresh()
            try:Path(target).write_text(json.dumps(redacted_report(status),indent=2),encoding="utf-8")
            except OSError:messagebox.showerror("Export","Unable to write report.",parent=root)
    def open_location():
        sel=locations.selection()
        if not sel:return
        path=Path(locations.set(sel[0],"path"))
        if path.exists() and os.name=="nt":os.startfile(str(path if path.is_dir() else path.parent))
    ttk.Button(actions,text="Refresh",style="Primary.TButton",command=refresh).pack(side="left",padx=(0,6))
    ttk.Button(actions,text="Open selected folder",command=open_location).pack(side="left",padx=(0,6))
    ttk.Button(actions,text="Export redacted report",command=export).pack(side="left")
    locations.bind("<Double-Button-1>",lambda e:open_location())
    if args.self_test:
        import tempfile
        from local_diagnostics import event
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);event(p,True,"session","started")
            s=snapshot(p,p);r=redacted_report(s)
            assert len(r["events"])==1 and "locations" not in r and str(p) not in json.dumps(r)
        root.update();args.self_test.write_text(json.dumps({"ok":True,"frozen":bool(getattr(sys,"frozen",False))}),encoding="utf-8");root.destroy();return
    refresh()
    ttk.Label(body,text="Manifest counts describe recorded deployment, not a fresh file-integrity audit. Enable recording in Manager Settings > Advanced.",wraplength=units(root,800),style="Muted.TLabel").pack(fill="x",pady=(8,0))
    root.mainloop()
if __name__=="__main__":main()
