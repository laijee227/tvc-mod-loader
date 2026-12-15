"""Single-window dark workspace for TvC Mod Loader."""
import base64, json, os, queue, tempfile, threading, webbrowser, time
from local_diagnostics import event as local_event,category as event_category
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
import gamebanana as gb
from metadata import info, thumbnail, preview_urls, preview_candidates, original_preview
from compatibility import detect_games, valid_game, sevenzip
from archive_store import Downloads
from advanced import create, switch, policy, conflicts as conflict_rows, register_protocol
from ui import dark, PALETTES, THEMES, BASE, palette_for, valid, contrast, mix, readable_hue
from library_view import COLUMNS,LABELS,bounded,widths,ordered_ids,fit_widths
from metadata import render_description
from typography import PRESETS, apply_fonts, normalize_scale
from library_actions import reorder,candidates,activate_update
from dialogs import Dialogs
from layout import FlowRow,units,wrap_label,center_dialog,fit_text,compact_count,download_group,HoverText
from colour_picker import choose_color
from skins import validate_skin,read_skin,load_skins
from release_channels import CHANNELS,check_releases
import compatibility_audit as audit

DEFAULTS={"thumbnails":True,"start_page":"Library","confirm_apply":True,"apply_before_launch":False,"sort":"Newest","game_path":"","theme":"Dark","typography":"Michroma / Sora","auto_updates":True,"custom_colors":{"bg":"#141820","panel":"#202631","accent":"#507AB5"},"column_widths":{},"on_close":"Close manager","after_play":"Keep open","font_scale":110,"discover_split":73,"release_channel":"Stable","missing_archive_prompts":True,"local_diagnostics":False}
def settings_read(path):
    try:
        raw=json.loads(path.read_text(encoding="utf-8"))
        result=DEFAULTS.copy()
        for key,default in DEFAULTS.items():
            if type(raw.get(key)) is type(default):result[key]=raw[key]
        if result["start_page"] not in ("Library","Discover","Downloads","Settings"):result["start_page"]="Library"
        if result["sort"] not in ("Newest","Likes","Views","Name"):result["sort"]="Newest"
        if result["theme"] not in THEMES:result["theme"]="Dark"
        if result["typography"] not in PRESETS:result["typography"]=DEFAULTS["typography"]
        if result["on_close"] not in ("Close manager","Minimise"):result["on_close"]="Close manager"
        if result["after_play"] not in ("Keep open","Minimise","Close manager"):result["after_play"]="Keep open"
        result["font_scale"]=normalize_scale(result["font_scale"])
        if result["release_channel"] not in CHANNELS:result["release_channel"]="Stable"
        result["discover_split"]=max(40,min(80,result["discover_split"]))
        result["column_widths"]=widths(result["column_widths"])
        result["custom_colors"]={k:result["custom_colors"].get(k) if valid(result["custom_colors"].get(k)) else DEFAULTS["custom_colors"][k] for k in ("bg","panel","accent")}
        return result
    except (OSError,ValueError,AttributeError):return DEFAULTS.copy()

class Workspace:
    def __init__(self,root,m,version,settings,save_settings,recovery_note=""):
        self.root=root;self.m=m;self.settings=settings;self.save_settings=save_settings;self.version=version;self.skins_path=m.data/"skins.json";self.skins=load_skins(self.skins_path)
        self.jobs=queue.Queue();self.busy=False;self.page=1;self.complete=False
        self.operation_event=None;self.record_event("session","started")
        self.missing_prompted=set();self.download_missing=set()
        self.records=[];self.images={};self.detail_images=[];self.selected=None;self.detail=None;self.active_download=None;self.store=Downloads(m.data);self.preview_bytes=None;self.pending_file_id=None;self.queue_running=False;self.batch_dialog=None;self.pending_catalog_id=None;self.detail_external=False
        self.status=tk.StringVar(value=recovery_note or "Ready • Game files remain untouched until Apply.")
        self.nav=tk.StringVar();self.appearance=dict(settings);self.dialog=Dialogs(root,self.appearance);self.library_sort=None;self.resize_start=None;self.update_results={};self.compat_results={};self.drag_ids=[];self.drag_start=None
        self.active_typography=settings["typography"]
        apply_fonts(root,self.active_typography,settings["font_scale"])
        root.title("TvC Mod Loader "+version)
        sw,sh=root.winfo_screenwidth(),root.winfo_screenheight()
        maxw,maxh=max(640,sw-units(root,24)),max(440,sh-units(root,54))
        root.geometry(f"{min(units(root,1200),maxw)}x{min(units(root,760),maxh)}")
        root.minsize(min(units(root,940),maxw),min(units(root,600),maxh))
        body=ttk.Frame(root);body.pack(fill="both",expand=True)
        self.sidebar=sidebar=ttk.Frame(body,padding=(10,10),width=164);sidebar.pack(side="left",fill="y");sidebar.pack_propagate(False)
        self.buttons={}
        for name in ("Library","Discover","Downloads","Settings"):
            b=ttk.Button(sidebar,text=name,style="TVCNav.TButton",command=lambda n=name:self.show(n));b.pack(fill="x",pady=3);self.buttons[name]=b
        ttk.Separator(sidebar).pack(fill="x",pady=8)
        self.imported_count=tk.StringVar(value="0");self.enabled_count=tk.StringVar(value="0")
        for label,var in (("Imported",self.imported_count),("Enabled",self.enabled_count)):
            stat=ttk.Frame(sidebar,style="Stat.TFrame",padding=(8,5));stat.pack(fill="x",pady=2)
            stat.columnconfigure(1,weight=1)
            ttk.Label(stat,textvariable=var,style=label+".StatNumber.TLabel",font="TVCModTitle",anchor="w").grid(row=0,column=0,sticky="w",padx=(0,8))
            ttk.Label(stat,text=label,style="Stat.TLabel",font="TVCBody",anchor="e").grid(row=0,column=1,sticky="e")
        self.container=ttk.Frame(body,padding=(12,12));self.container.pack(side="left",fill="both",expand=True)
        self.pages={}
        for name in self.buttons:
            f=ttk.Frame(self.container);self.pages[name]=f
        self.make_library();self.make_discover();self.make_downloads();self.make_settings()
        for page in self.pages.values():
            self.adopt_flows(page)
        foot=ttk.Frame(root,padding=(12,4),style="StatusFooter.TFrame");foot.pack(side="bottom",fill="x",before=body)
        self.status_line=ttk.Frame(foot,style="StatusFooter.TFrame");self.status_line.pack(fill="x")
        ttk.Label(self.status_line,textvariable=self.status,wraplength=850,style="StatusFooter.TLabel").pack(side="left",fill="x",expand=True)
        self.progress_note=tk.StringVar(value="")
        ttk.Label(self.status_line,textvariable=self.progress_note,style="StatusFooter.TLabel",font="TVCBodyBold").pack(side="right",padx=(8,0))
        self.bar=ttk.Progressbar(foot,mode="indeterminate",style="Operation.Horizontal.TProgressbar")
        self.progress_hide=None;self.middle_scroll=None;self.middle_job=None
        self.root.bind_all("<MouseWheel>",self.wheel_scroll,add="+")
        self.root.bind_all("<Control-MouseWheel>",self.zoom_wheel,add="+")
        self.root.bind_all("<Button-2>",self.middle_toggle,add="+")
        self.root.bind_all("<Button-1>",self.stop_middle,add="+")
        self.root.bind_class("TCombobox","<MouseWheel>",self.wheel_scroll)
        self.install_scroll_bindings()
        self.root.bind("<Control-q>",lambda e:self.exit_manager())
        self.compat_results=audit.scan(self.m);self.refresh_library();self.refresh_downloads();self.apply_theme();self.show(settings["start_page"])
        root.protocol("WM_DELETE_WINDOW",self.close);root.after(100,self.poll);root.after(800,self.poll_inbox);root.after(350,self.poll_queue);root.after(12000,self.auto_update_tick);root.after(3000,self.watch_archives)
    def adopt_flows(self,widget):
        if isinstance(widget,FlowRow):widget.adopt()
        for child in widget.winfo_children():self.adopt_flows(child)
    def refresh_flows(self,widget):
        if isinstance(widget,FlowRow):widget.signature=None;widget.schedule()
        for child in widget.winfo_children():self.refresh_flows(child)
    def heading(self,frame,title,sub):
        top=ttk.Frame(frame);top.pack(fill="x")
        label=ttk.Label(top,text=title,font="TVCHeading");label.grid(row=0,column=0,sticky="w")
        actions=FlowRow(top)
        ttk.Button(actions,text="Save",command=lambda:self.guard(self.save_profile)).pack(side="left")
        ttk.Button(actions,text="Save & Apply",command=lambda:self.guard(self.apply)).pack(side="left")
        ttk.Button(actions,text="Save & Quit",command=lambda:self.guard(self.save_quit)).pack(side="left")
        ttk.Button(actions,text="Save & Play",style="Primary.TButton",command=lambda:self.guard(self.launch)).pack(side="left")
        explanations={"Save":"Save the selected profile without changing game files.","Save & Apply":"Save the profile and deploy its selected mods. The game must be closed.","Save & Quit":"Save the profile and close the manager without applying mods.","Save & Play":"Save, deploy the selected mods and launch the game."}
        for b in actions.pack_slaves():
            name=b.cget("text")
            HoverText(b,lambda e,n=name:(n,explanations[n]),lambda:palette_for(self.appearance))
        top.columnconfigure(0,weight=1)
        actions.grid(row=1,column=0,sticky="ew",pady=(units(top,4),0))
        def fit(_=None):
            if top.winfo_width()<20:return
            children=actions.items or actions.pack_slaves()
            needed=sum(c.winfo_reqwidth() for c in children)+units(top,4)*max(0,len(children)-1)
            # Explicitly allocate width to the right group to avoid feedback from place geometry.
            if label.winfo_reqwidth()+needed+units(top,12)<=top.winfo_width():
                actions.configure(width=needed+units(top,4))
                actions.grid(row=0,column=1,columnspan=1,sticky="e",pady=0)
            else:
                actions.grid(row=1,column=0,columnspan=2,sticky="ew",pady=(units(top,4),0))
            actions.schedule()
        top.bind("<Configure>",fit)
        if not hasattr(self,"heading_fits"):self.heading_fits=[]
        self.heading_fits.append(fit)
        sublabel=ttk.Label(frame,text=sub,style="Muted.TLabel",wraplength=850)
        sublabel.pack(anchor="w",fill="x",pady=(units(frame,4),units(frame,8)));wrap_label(sublabel)
    def guard(self,fn):
        if self.busy: self.status.set("Please finish the active operation first.");return
        try:fn()
        except Exception as e:self.status.set(str(e));self.dialog.showerror("TvC Mod Loader",str(e),parent=self.root)
    def show(self,name):
        for f in self.pages.values():f.pack_forget()
        self.pages[name].pack(fill="both",expand=True)
        self.nav.set(name)
        self.refresh_flows(self.pages[name])
        for key,b in self.buttons.items():b.configure(text=key,style="Active.TVCNav.TButton" if key==name else "TVCNav.TButton")
        if name=="Downloads":self.refresh_downloads()
        if name=="Discover":
            self.root.after_idle(self.fit_discover_split)
            if not self.records and not self.busy:self.load_catalog()
    def record_event(self,operation,outcome,elapsed=None):
        local_event(self.m.data,self.settings.get("local_diagnostics",False),operation,outcome,elapsed)
    def run(self,fn,done,label):
        if self.busy:return
        self.busy=True;self.operation_event=(event_category(label),time.monotonic());self.record_event(self.operation_event[0],"started");self.begin_progress(label)
        def worker():
            try:self.jobs.put(("done",done,fn()))
            except Exception as e:self.jobs.put(("error",None,str(e)))
        threading.Thread(target=worker,daemon=True).start()
    def poll(self):
        try:
            while True:
                kind,fn,value=self.jobs.get_nowait()
                if kind=="progress":
                    n,total=value
                    self.download_progress["value"]=100*n/total
                    self.set_progress(n,total)
                    self.status.set(f"Downloading {n/1024**2:.1f} / {total/1024**2:.1f} MiB");continue
                if kind=="operation_progress":
                    n,total,label=value;self.set_progress(n,total);self.status.set(label);continue
                self.busy=False
                active=self.operation_event;self.operation_event=None
                self.finish_progress(kind!="error")
                if kind=="error":
                    if active:self.record_event(active[0],"failed",time.monotonic()-active[1])
                    was_download=self.active_download is not None
                    if self.active_download:
                        row=self.active_download;row["status"]="Download failed";self.store.save();self.refresh_downloads();self.active_download=None
                    self.status.set(value)
                    if not was_download:self.dialog.showerror("TvC Mod Loader",value,parent=self.root)
                else:
                    try:
                        fn(value)
                        if active:self.record_event(active[0],"ok" if self.progress_note.get()!="Not completed" else "failed",time.monotonic()-active[1])
                    except Exception as e:
                        if active:self.record_event(active[0],"failed",time.monotonic()-active[1])
                        self.record_event("ui_callback","failed");self.finish_progress(False);self.status.set(str(e));self.dialog.showerror("TvC Mod Loader",str(e),parent=self.root)
        except queue.Empty:pass
        if not self.busy and self.pending_catalog_id is not None and self.batch_dialog is None and not self.root.grab_current():
            ident=self.pending_catalog_id;self.pending_catalog_id=None
            if self.nav.get()=="Discover" and self.catalog.selection()==(str(ident),):
                self.load_detail(ident,external=False)
        self.root.after(100,self.poll)
    def begin_progress(self,label):
        if self.progress_hide:
            self.root.after_cancel(self.progress_hide);self.progress_hide=None
        self.status.set(label);self.progress_note.set("Working…")
        self.bar.stop();self.bar.configure(mode="indeterminate",maximum=100,value=0);self.bar.pack(fill="x",pady=(4,1));self.bar.start(25)
        self.root.update_idletasks()
    def set_progress(self,n,total):
        total=max(1,total);n=max(0,min(n,total))
        self.bar.stop();self.bar.configure(mode="determinate",maximum=total,value=n)
        self.progress_note.set(f"{int(100*n/total)}%")
    def finish_progress(self,ok=True):
        self.bar.stop()
        if ok:
            self.set_progress(1,1);self.progress_note.set("Complete · 100%")
        else:
            self.set_progress(0,1);self.progress_note.set("Not completed")
        self.root.update_idletasks()
        if self.progress_hide:self.root.after_cancel(self.progress_hide)
        self.progress_hide=self.root.after(1800,self.hide_progress)
    def hide_progress(self):
        self.progress_hide=None
        if not self.busy:self.bar.pack_forget();self.progress_note.set("")
    def install_scroll_bindings(self):
        self.root.bind_class("TVCScroll","<MouseWheel>",self.wheel_scroll)
        self.root.bind_class("TVCScroll","<Control-MouseWheel>",self.zoom_wheel)
        self.root.bind_class("TVCScroll","<Button-2>",self.middle_toggle)
        def walk(w):
            tags=w.bindtags()
            if "TVCScroll" not in tags:w.bindtags(("TVCScroll",)+tags)
            for child in w.winfo_children():walk(child)
        walk(self.root)
    def scroll_target(self,event):
        # Walk hovered widgets, not the widget that happened to have focus.
        try:w=self.root.winfo_containing(event.x_root,event.y_root)
        except tk.TclError:w=None
        w=w or getattr(event,"widget",None)
        while w:
            if w in (getattr(self,"desc",None),getattr(self,"credits",None)):return self.detail_canvas
            if isinstance(w,(ttk.Treeview,tk.Text,tk.Canvas)) and hasattr(w,"yview"):
                try:
                    a,b=w.yview()
                    if b-a<.999:return w
                except (tk.TclError,ValueError):pass
            w=getattr(w,"master",None)
        return None
    def zoom_wheel(self,event):
        if self.root.grab_current():return "break"
        delta=event.delta
        if delta:
            self.adjust_font_scale((1 if delta>0 else -1)*5*max(1,abs(delta)//120))
            self.status.set("Font size "+self.scale_note.get()+" — Save preferences to keep it.")
        return "break"
    def wheel_scroll(self,event):
        if getattr(event,"state",0)&4:return self.zoom_wheel(event)
        w=self.scroll_target(event)
        if w is not None:
            delta=event.delta
            if delta:w.yview_scroll(-max(1,abs(delta)//120)* (1 if delta>0 else -1)*3,"units")
            return "break"
    def middle_toggle(self,event):
        if self.middle_scroll:self.stop_middle();return "break"
        w=self.scroll_target(event)
        if w is not None:
            self.middle_scroll=(w,event.y_root);self.middle_tick();return "break"
    def middle_tick(self):
        self.middle_job=None
        if not self.middle_scroll:return
        w,y=self.middle_scroll
        try:
            if not w.winfo_ismapped():self.stop_middle();return
            d=self.root.winfo_pointery()-y
            if abs(d)>10:w.yview_scroll(max(-12,min(12,int(d/20) or (1 if d>0 else -1))),"units")
            self.middle_job=self.root.after(50,self.middle_tick)
        except tk.TclError:self.stop_middle()
    def stop_middle(self,event=None):
        self.middle_scroll=None
        if self.middle_job:
            self.root.after_cancel(self.middle_job);self.middle_job=None
    def close(self):
        if self.settings["on_close"]=="Minimise":self.root.iconify();return
        self.exit_manager()
    def exit_manager(self):
        if self.busy:self.status.set("An operation is running; close after it finishes.");return
        self.record_event("session","closed");self.stop_middle();self.root.destroy()
    def button(self,f,text,fn,side="left"):
        b=ttk.Button(f,text=text,command=lambda:self.guard(fn));b.pack(side=side,padx=(0,5));return b
    def make_library(self):
        f=self.pages["Library"];self.heading(f,"Mod library","Drag to reorder. Lower rows win only when using load order.")
        row=FlowRow(f);row.pack(fill="x",pady=(0,10))
        self.kind=tk.StringVar(value="auto")
        ttk.Combobox(row,textvariable=self.kind,values=["auto","structured","mods","textures"],state="readonly",width=13).pack(side="left",padx=(0,5))
        self.button(row,"Add files...",lambda:self.import_mod(True));self.button(row,"Add folder...",lambda:self.import_mod(False))
        self.toggle_selected_button=self.button(row,"Enable selected",self.toggle)
        self.toggle_all_button=self.button(row,"Enable all",self.toggle_all)
        profiles=FlowRow(f);profiles.pack(fill="x",pady=(0,8))
        ttk.Label(profiles,text="Profile").pack(side="left",padx=5)
        self.profile=tk.StringVar(value=self.m.state["active_profile"])
        self.profile_box=ttk.Combobox(profiles,textvariable=self.profile,values=list(self.m.state["profiles"]),state="readonly",width=16)
        self.profile_box.pack(side="left",padx=4);self.profile_box.bind("<<ComboboxSelected>>",lambda e:self.guard(self.switch_profile))
        self.button(profiles,"New profile",self.new_profile)
        self.priority=tk.StringVar(value=self.policy_label())
        self.priority_box=ttk.Combobox(profiles,textvariable=self.priority,values=["Block conflicts","Use load order"],state="readonly",width=18)
        self.priority_box.pack(side="right");self.priority_box.bind("<<ComboboxSelected>>",lambda e:self.guard(self.set_priority))
        ttk.Label(profiles,text="Conflict policy").pack(side="right",padx=5)
        area=ttk.Frame(f);area.pack(fill="both",expand=True)
        area.columnconfigure(0,weight=1);area.rowconfigure(0,weight=1)
        self.library=ttk.Treeview(area,columns=("name","type","files","source","update"),show="tree headings",selectmode="extended")
        self.checkbox_images=self.make_checkboxes()
        for key,w in widths(self.settings.get("column_widths")).items():
            self.library.heading(key,text=LABELS[key],command=self.master_toggle if key=="#0" else lambda k=key:self.sort_library(k))
            self.library.column(key,width=w,minwidth=COLUMNS[key][0],stretch=False,anchor="center" if key in ("#0","files") else "w")
        vbar=ttk.Scrollbar(area,orient="vertical",command=self.library.yview)
        self.library.configure(yscrollcommand=vbar.set)
        self.library.grid(row=0,column=0,sticky="nsew");vbar.grid(row=0,column=1,sticky="ns")
        self.library.bind("<Configure>",lambda e:self.fit_library(e.width))
        self.library.bind("<Shift-MouseWheel>",lambda e:"break")
        self.library.bind("<Button-1>",self.library_press)
        self.library.bind("<B1-Motion>",self.library_drag)
        self.library.bind("<ButtonRelease-1>",self.library_drop)
        self.library.bind("<Double-Button-1>",self.fit_column)
        self.library.bind("<<TreeviewSelect>>",lambda e:self.refresh_toggle_buttons())
        self.library.bind("<space>",lambda e:(self.guard(self.toggle),"break")[1])
        self.library.bind("<Control-a>",lambda e:(self.library.selection_set(self.library.get_children()),"break")[1])
        row=FlowRow(f);row.pack(side="bottom",fill="x",before=area,pady=(0,4))
        self.button(row,"Compatibility report",self.compatibility_report);self.button(row,"Load-order view",self.clear_library_sort)
        self.open_mod_button=self.button(row,"Open mod folder",self.open_mod_folder)
        row=FlowRow(f);row.pack(side="bottom",fill="x",before=area,pady=(4,4))
        self.button(row,"Inspect conflicts",self.conflicts);self.button(row,"Priority up",lambda:self.move(-1));self.button(row,"Priority down",lambda:self.move(1));self.button(row,"Check updates",self.updates);self.button(row,"Review updates",self.review_updates)
    def refresh_library(self):
        selected=self.library.selection()
        self.library.delete(*self.library.get_children())
        for p in self.m.state["packs"]:
            src=p.get("source",{});result=self.update_results.get(p["id"],{})
            update="Backup" if p.get("superseded_by") else ("Available" if result.get("files") else ("Version changed" if result.get("version_changed") else (src.get("version") or src.get("observed_version",""))))
            issues=self.compat_results.get(p["id"],{}).get("issues",[])
            remote=result.get("remote","")
            if not p.get("superseded_by"):
                if remote in {"Deprecated","Unavailable","Archive retired","File unlisted","File not eligible"}:update=remote
                elif any(k=="Missing" for k,_ in issues):update="Asset missing"
                elif any(k=="Review" for k,_ in issues):update="Game changed"
                elif not update and issues:update="Unverified"
                elif not update and remote in {"Unverified","Check failed"}:update=remote
            self.library.insert("","end",iid=p["id"],image=self.checkbox_images[bool(p["enabled"])],values=(p["name"],", ".join(p.get("types",[])) or "Imported",p["files"],src.get("provider","Local"),update))
        kept=[i for i in selected if self.library.exists(i)]
        if kept:self.library.selection_set(kept)
        n=sum(p["enabled"] for p in self.m.state["packs"])
        self.imported_count.set(str(len(self.m.state["packs"])));self.enabled_count.set(str(n));self.apply_library_sort()
        self.profile.set(self.m.state["active_profile"]);self.profile_box.configure(values=list(self.m.state["profiles"]));self.priority.set(self.policy_label());self.refresh_toggle_buttons()
    def refresh_toggle_buttons(self):
        ids=set(self.library.selection());packs=self.m.state["packs"]
        selected=[p for p in packs if p["id"] in ids]
        self.toggle_selected_button.configure(text="Disable selected" if selected and all(p["enabled"] for p in selected) else "Enable selected")
        self.toggle_selected_button.state(["!disabled"] if selected else ["disabled"])
        self.open_mod_button.state(["!disabled"] if len(selected)==1 else ["disabled"])
        eligible=[p for p in packs if not p.get("superseded_by")]
        self.toggle_all_button.configure(text="Disable all" if eligible and all(p["enabled"] for p in eligible) else "Enable all")
        self.toggle_all_button.state(["!disabled"] if packs else ["disabled"])
        if isinstance(self.toggle_all_button.master,FlowRow):self.toggle_all_button.master.schedule()
    def open_mod_folder(self):
        selected=self.library.selection()
        if len(selected)!=1:raise ValueError("Select one mod")
        path=self.m.package_path(selected[0])
        if not path.is_dir():raise ValueError("Mod folder is missing")
        os.startfile(path)
    def toggle_all(self):
        eligible=[p for p in self.m.state["packs"] if not p.get("superseded_by")]
        enabled=not all(p["enabled"] for p in eligible)
        for p in self.m.state["packs"]:p["enabled"]=enabled and not p.get("superseded_by")
        self.m.save();self.refresh_library();self.status.set("Saved selection. Save & Apply to deploy.")
    def policy_label(self):
        return "Use load order" if policy(self.m.state)=="priority" else "Block conflicts"
    def master_toggle(self):
        self.guard(self.toggle_all)
    def sort_library(self,key):
        previous=self.library_sort
        self.library_sort=(key,not previous[1] if previous and previous[0]==key else True)
        self.apply_library_sort()
        self.status.set("View sorted. Actual load order unchanged.")
    def apply_library_sort(self):
        for key in LABELS:
            arrow=(" ▲" if self.library_sort[1] else " ▼") if self.library_sort and self.library_sort[0]==key else ""
            self.library.heading(key,text=LABELS[key]+arrow)
        if self.library_sort:
            for i,ident in enumerate(ordered_ids(self.library,*self.library_sort)):self.library.move(ident,"",i)
    def clear_library_sort(self):
        self.library_sort=None;self.refresh_library();self.status.set("Load-order view restored. Drag to change priority.")
    def col_key(self,column):
        return "#0" if column=="#0" else self.library["columns"][int(column[1:])-1]
    def fit_library(self,viewport=None,preferred=None,requested=None):
        total=(viewport if viewport is not None else self.library.winfo_width())-4
        if total<sum(v[0] for v in COLUMNS.values()):return
        raw=dict(self.settings.get("column_widths",{})) if requested is None else requested
        for k,w in fit_widths(raw,total,preferred).items():self.library.column(k,width=w)
        self.library.xview_moveto(0)
    def resize_column(self,k,w):
        raw={key:self.library.column(key,"width") for key in COLUMNS}
        raw[k]=w;self.fit_library(preferred=k,requested=raw)
    def remember_widths(self):
        self.settings["column_widths"]={k:self.library.column(k,"width") for k in COLUMNS}
        self.save_settings(self.settings)
    def reset_widths(self):
        self.fit_library(requested=widths());self.remember_widths();self.status.set("Default library column widths restored.")
    def fit_column(self,event):
        if self.library.identify_region(event.x,event.y)!="separator":return
        import tkinter.font as font
        k=self.col_key(self.library.identify_column(event.x))
        f=font.nametofont("TVCData",root=self.root)
        values=[LABELS[k]]+([self.library.set(i,k) for i in self.library.get_children()] if k!="#0" else [])
        self.resize_column(k,max(f.measure(str(v)) for v in values)+32)
        self.resize_start=None;self.remember_widths();return "break"
    def library_press(self,event):
        self.drag_start=None;self.drag_ids=[];self.resize_start=None
        region=self.library.identify_region(event.x,event.y)
        if region=="separator":
            k=self.col_key(self.library.identify_column(event.x))
            self.resize_start=(k,event.x,self.library.column(k,"width"));return "break"
        if region=="heading":return
        if self.library_sort is not None:
            return self.check_click(event)
        if self.check_click(event)=="break":return "break"
        ident=self.library.identify_row(event.y)
        if ident and not self.busy and not event.state & 5:
            self.drag_start=(event.x,event.y);self.drag_ids=list(self.library.selection()) if ident in self.library.selection() else [ident]
    def library_drag(self,event):
        if self.resize_start:
            k,x,w=self.resize_start;self.resize_column(k,w+event.x-x);return "break"
        if not self.drag_start or not self.drag_ids:return
        if abs(event.y-self.drag_start[1])>=5:self.library.configure(cursor="hand2")
    def library_drop(self,event):
        if self.resize_start:
            self.resize_start=None;self.remember_widths();return "break"
        start=self.drag_start;ids=self.drag_ids;self.drag_start=None;self.drag_ids=[];self.library.configure(cursor="")
        if not start or abs(event.y-start[1])<5 or self.busy:return
        target=self.library.identify_row(event.y)
        if target:
            b=self.library.bbox(target)
            if b and reorder(self.m.state,ids,target,event.y>b[1]+b[3]/2):
                self.m.save();self.refresh_library();self.library.selection_set(ids);self.status.set("Priority saved. Lower rows win in load-order mode.")
        return "break"
    def make_checkboxes(self):
        from PIL import Image,ImageDraw,ImageTk
        images={}
        font=self.root._tvc_fonts["TVCBody"]
        size=max(units(self.root,18),round(font.metrics("linespace")*.82))
        pal=palette_for(self.appearance)
        for enabled in (False,True):
            im=Image.new("RGBA",(size,size));draw=ImageDraw.Draw(im)
            border=max(1,size//12);draw.rounded_rectangle((1,1,size-2,size-2),radius=max(2,size//7),fill=pal["accent"] if enabled else pal["panel"],outline=readable_hue(pal["border"],pal["panel"]),width=border)
            if enabled:draw.line([(round(size*.24),round(size*.51)),(round(size*.43),round(size*.70)),(round(size*.76),round(size*.30))],fill=pal["accent_text"],width=max(2,size//9),joint="curve")
            images[enabled]=ImageTk.PhotoImage(im,master=self.root)
        return images
    def update_settings_checks(self):
        for check in self.settings_checks:
            # Image plus text uses native ttk checkbutton interaction, with no tiny native indicator.
            check.configure(image=self.checkbox_images[bool(check.variable.get())])
        style=ttk.Style(self.root)
        style.layout("Uniform.TCheckbutton",[("Checkbutton.padding",{"sticky":"nswe","children":[("Checkbutton.focus",{"sticky":"nswe","children":[("Checkbutton.label",{"sticky":"nswe"})]})]})])
        style.configure("Uniform.TCheckbutton",font="TVCBody",padding=(units(self.root,4),units(self.root,3)))
    def check_click(self,event):
        if self.library.identify_region(event.x,event.y)=="tree" and self.library.identify_column(event.x)=="#0":
            ident=self.library.identify_row(event.y)
            if ident:
                def flip():
                    p=next(x for x in self.m.state["packs"] if x["id"]==ident)
                    p["enabled"]=not p["enabled"];self.m.save();self.refresh_library();self.status.set("Selection saved. Save & Apply to deploy.")
                self.guard(flip);return "break"
    def import_mod(self,archive):
        if not archive:
            path=filedialog.askdirectory(parent=self.root)
            if not path:return
            paths=[Path(path)]
        else:
            paths=list(map(Path,filedialog.askopenfilenames(parent=self.root,filetypes=[("Mod files","*.zip *.rar *.7z *.fpk *.png"),("Archives","*.zip *.rar *.7z"),("All files","*.*")])))
        if not paths:return
        from local_import import import_loose
        archives=[p for p in paths if p.is_dir() or p.suffix.lower() in {".zip",".rar",".7z"}]
        loose=[p for p in paths if p not in archives]
        texture=bool(loose) and all(p.suffix.lower()==".png" and p.name.lower().startswith("tex1_") for p in loose)
        prefix=None
        if loose and not texture:
            prefix=self.dialog.askstring("Asset destination","Enter the exact existing disc directory for these loose files, e.g. fpack/chr/rol",parent=self.root)
        kind=self.kind.get();tasks=len(archives)+bool(loose and (texture or prefix))
        if not tasks:return
        def work():
            errors=[];count=0;done=0
            for p in archives:
                self.jobs.put(("operation_progress",None,(done,tasks,"Importing "+p.name)))
                try:self.m.import_pack(p,kind);count+=1
                except Exception as e:errors.append(p.name+": "+str(e))
                done+=1
            if loose and (texture or prefix):
                self.jobs.put(("operation_progress",None,(done,tasks,"Importing loose assets")))
                try:import_loose(self.m,loose,prefix);count+=1
                except Exception as e:errors.append("Loose files: "+str(e))
            return count,errors
        def complete(result):
            count,errors=result;self.refresh_library();self.status.set(f"Imported {count} package(s), disabled. {len(errors)} failed.")
            if errors:
                self.finish_progress(False);self.dialog.showwarning("Import results","\n".join(errors),parent=self.root)
        self.run(work,complete,"Importing local files...")
    def set_selected(self,enabled):
        ids=set(self.library.selection())
        if not ids:return
        for p in self.m.state["packs"]:
            if p["id"] in ids:p["enabled"]=enabled
        self.m.save();self.refresh_library();self.status.set("Selection saved. Save & Apply to deploy.")
    def chosen_pack(self):
        ids=self.library.selection()
        return next((p for p in self.m.state["packs"] if ids and p["id"]==ids[0]),None)
    def toggle(self):
        ids=set(self.library.selection());packs=[p for p in self.m.state["packs"] if p["id"] in ids]
        if packs:self.set_selected(not all(p["enabled"] for p in packs))
    def disable(self):
        for p in self.m.state["packs"]:p["enabled"]=False
        self.m.save();self.refresh_library();self.status.set("All selected mods disabled. Apply to restore baseline.")
    def open_library(self):
        p=self.chosen_pack()
        if p and p.get("source",{}).get("mod_id"):webbrowser.open(f"https://gamebanana.com/mods/{int(p['source']['mod_id'])}")
    def new_profile(self):
        name=self.dialog.askstring("New profile","Profile name:",parent=self.root)
        if not name:return
        clone=self.dialog.askyesno("New profile","Copy current selection? No creates an empty profile.",parent=self.root)
        create(self.m.state,name,clone);self.m.save();self.refresh_library();self.status.set("Profile created. Apply to activate in-game.")
    def switch_profile(self):
        switch(self.m.state,self.profile.get());self.m.save();self.refresh_library();self.status.set("Profile selected. Apply before launching through Steam.")
    def set_priority(self):
        value="priority" if self.priority.get()=="Use load order" else "block"
        if value=="priority" and not self.dialog.askyesno("Allow priority overrides","Lower enabled packages win managed file conflicts. Existing unmanaged files remain protected. Continue?",parent=self.root):
            self.priority.set(self.policy_label());return
        self.m.state["profiles"][self.m.state["active_profile"]]["policy"]=value;self.m.save()
    def move(self,delta):
        if self.library_sort is not None:
            self.status.set("Switch to Load-order view to reorder mods.");return
        p=self.chosen_pack()
        if not p:return
        items=self.m.state["packs"];i=items.index(p);j=i+delta
        if 0<=j<len(items):
            items[i],items[j]=items[j],items[i];self.m.save();self.refresh_library();self.status.set("Priority changed. Lower rows win only in priority mode.")
    def conflicts(self):
        from manager import tree
        rows=conflict_rows(self.m,tree)
        if not rows:
            n=sum(len(v) for v in self.m.plan().values());self.status.set(f"No selected-package conflicts: {n} files. Apply checks destination integrity.");return
        text="Conflicting managed files (later row wins only in priority mode):\n\n"+"\n".join(f"{k}/{rel}\n  {a} -> {b}" for k,rel,a,b in rows[:100])
        self.dialog.showinfo("Conflict inspection",text,parent=self.root)
    def updates(self,automatic=False):
        packs=[p.copy() for p in self.m.state["packs"] if p.get("source",{}).get("provider")=="GameBanana" and not p.get("superseded_by")]
        if not packs:
            if not automatic:self.status.set("No GameBanana packages in the library.")
            return
        def fetch():
            results={}
            for p in packs:
                try:
                    remote,d=audit.remote_status(p["source"])
                    d=d or {}
                    results[p["id"]]={"remote":remote,"detail":d,"files":candidates(p,d) if remote not in {"Deprecated","Unavailable","Unverified","Check failed"} else [],"name":p["name"],"version":d.get("_sVersion") or "Not listed","version_changed":bool((p["source"].get("version") or p["source"].get("observed_version")) and d.get("_sVersion") and (p["source"].get("version") or p["source"].get("observed_version"))!=d["_sVersion"])}
                except Exception as e:results[p["id"]]={"name":p["name"],"files":[],"error":str(e)}
            return results
        def done(results):
            changed=False
            for p in self.m.state["packs"]:
                r=results.get(p["id"],{});src=p.get("source",{})
                version=r.get("detail",{}).get("_sVersion")
                if version and not (src.get("version") or src.get("observed_version")) and any(f.get("_idRow")==src.get("file_id") and str(f.get("_sMd5Checksum","")).lower()==str(src.get("md5","")).lower() and src.get("md5") for f in r["detail"].get("_aFiles",[])):
                    src["observed_version"]=version;changed=True
            if changed:self.m.save()
            self.update_results=results;self.compat_results=audit.scan(self.m);self.refresh_library()
            n=sum(bool(r["files"]) for r in results.values());failed=sum("error" in r or r.get("remote")=="Check failed" for r in results.values())
            self.status.set(f"Update check: {n} mod(s) with candidate archives, {failed} failed checks.")
            if not automatic:self.review_updates()
        self.run(fetch,done,"Checking GameBanana for updates...")
    def auto_update_tick(self):
        if self.busy or self.queue_running or self.root.grab_current():
            self.root.after(15000,self.auto_update_tick);return
        if self.settings["auto_updates"]:self.updates(True)
        self.root.after(1800000,self.auto_update_tick)
    def review_updates(self):
        if not self.update_results:self.updates();return
        rows=[(ident,r) for ident,r in self.update_results.items() if r["files"]]
        if not rows:
            errors=[r["name"]+": "+r["error"] for r in self.update_results.values() if "error" in r]
            changed=[r["name"]+": "+r["version"] for r in self.update_results.values() if r.get("version_changed")]
            self.dialog.showinfo("Mod updates","No newer eligible archives detected."+("\n\nPublished version labels changed (no changed archive detected):\n"+"\n".join(changed) if changed else "")+("\n\nFailed checks:\n"+"\n".join(errors) if errors else ""),parent=self.root);return
        win=tk.Toplevel(self.root);win.title("Review mod updates");win.transient(self.root);win.grab_set();self.batch_dialog=win
        win.configure(background=palette_for(self.appearance)["bg"])
        f=ttk.Frame(win,padding=16);f.pack(fill="both",expand=True)
        ttk.Label(f,text="Review updates",font="TVCModTitle").pack(anchor="w")
        ttk.Label(f,text="Newer archives may be alternate variants. Choose explicitly. Previous packages are retained as disabled backups. Save & Apply is still required.",wraplength=570).pack(anchor="w",pady=6)
        choices=[]
        for ident,r in rows:
            ttk.Label(f,text=r["name"]+" | Published version: "+r["version"],wraplength=570).pack(anchor="w",pady=(6,0))
            cb=ttk.Combobox(f,state="readonly",width=60,values=["Skip"]+[x["_sFile"] for x in r["files"]]);cb.current(0);cb.pack(fill="x")
            choices.append((ident,r,cb))
        def close():
            self.batch_dialog=None;win.destroy()
        def confirm():
            selected=[(dict(r["detail"],_update_of=ident),r["files"][cb.current()-1]) for ident,r,cb in choices if cb.current()>0]
            if selected:
                try:self.add_queue(selected);close()
                except Exception as e:self.dialog.showerror("Queue updates",str(e),parent=win)
        win.protocol("WM_DELETE_WINDOW",close)
        ttk.Button(f,text="Queue updates",command=confirm).pack(anchor="e",pady=8)
        ttk.Button(f,text="Cancel",command=close).pack(anchor="e")
    def compatibility_report(self):
        self.compat_results=audit.scan(self.m);self.refresh_library()
        from manager import tree
        lines=["Static checks only; an unchanged file is not proof of gameplay compatibility."]
        for p in self.m.state["packs"]:
            r=self.compat_results.get(p["id"],{});remote=self.update_results.get(p["id"],{}).get("remote","Not checked")
            lines.append("\n"+p["name"]+" — "+("Enabled" if p["enabled"] else "Disabled")+" | "+remote)
            lines.append("Baseline: "+r.get("first_observed","Not recorded"))
            lines.extend(k+": "+v for k,v in r.get("issues",[]))
            if not r.get("issues"):lines.append("No local changes detected against first observation.")
        conflicts=conflict_rows(self.m,tree)
        if conflicts:
            lines.append("\nEnabled mod overlaps:")
            lines.extend(f"{a} vs {b}: {k}/{rel}" for k,rel,a,b in conflicts)
        self.dialog.showinfo("Compatibility report","\n".join(lines),parent=self.root)
    def save_profile(self):
        from manager import atomic_json
        self.begin_progress("Saving profile...")
        try:
            self.m.save()
            profile=self.m.state["active_profile"]
            atomic_json(self.m.data/"saved-profile.json",{"active_profile":profile,"profiles":self.m.state["profiles"]})
        except Exception:self.record_event("profile_save","failed");self.finish_progress(False);raise
        self.record_event("profile_save","ok");self.status.set("Profile saved. Deployed game files unchanged.");self.finish_progress();return True
    def save_quit(self):
        if self.busy:return
        try:
            plan=self.m.plan()
            prior=self.m.state.get("deployed",{})
            pending=any({key:h for key,(_,_,h) in files.items()}!=prior.get(k,{}) for k,files in plan.items())
        except (OSError,ValueError):pending=True
        note=[]
        if pending:note.append("Your selected mods have not been applied. The game will keep its currently deployed mods.")
        if self.pref_state.get()=="Unsaved changes":note.append("Unsaved appearance or application preferences will not be kept.")
        if note and not self.dialog.askyesno("Save & Quit","\n\n".join(note)+"\n\nSave the profile and close without applying?",parent=self.root):return
        if self.save_profile():
            self.queue_running=False
            self.exit_manager()
    def apply(self,play=False):
        if not self.save_profile():return False
        self.compat_results=audit.scan(self.m);self.refresh_library()
        warnings=[]
        for p in self.m.state["packs"]:
            if not p["enabled"]:continue
            for k,v in self.compat_results.get(p["id"],{}).get("issues",[]):
                if k in {"Missing","Review"}:warnings.append(p["name"]+": "+v)
            remote=self.update_results.get(p["id"],{}).get("remote")
            if remote in {"Deprecated","Unavailable","Archive retired","File unlisted","File not eligible"}:warnings.append(p["name"]+": "+remote)
        if warnings and not self.dialog.askyesno("Compatibility warning","Review before deploying. No gameplay compatibility guarantee.\n\n"+"\n".join(warnings)+"\n\nProceed anyway?",parent=self.root):return False
        if self.settings["confirm_apply"] and not self.dialog.askyesno("Save & Apply","Deploy saved profile now? The game must be closed.",parent=self.root):return False
        def done(n):
            self.status.set(f"Profile saved and applied ({n} files).")
            if play:
                self.m.launch();self.record_event("game_launch","ok");self.status.set("Profile saved and applied. Game launch requested.")
                action=self.settings["after_play"]
                if action=="Minimise":self.root.iconify()
                elif action=="Close manager":
                    self.queue_running=False
                    self.root.after_idle(self.exit_manager)
        self.run(lambda:self.m.apply(progress=lambda n,t,label:self.jobs.put(("operation_progress",None,(n,t,label)))),done,"Applying saved profile...")
        return True
    def launch(self):
        self.apply(play=True)
    def make_discover(self):
        f=self.pages["Discover"];self.heading(f,"Discover mods","GameBanana • Tatsunoko vs. Capcom: Ultimate All-Stars")
        row=FlowRow(f);row.pack(fill="x",pady=(0,8))
        self.query=tk.StringVar();ttk.Label(row,text="Search").pack(side="left");ttk.Entry(row,textvariable=self.query,width=18).pack(side="left",padx=(0,5))
        self.query.trace_add("write",lambda *_:self.render_catalog())
        self.sort=tk.StringVar(value=self.settings["sort"])
        cb=ttk.Combobox(row,textvariable=self.sort,values=["Newest","Likes","Views","Name"],state="readonly",width=10);cb.pack(side="left",padx=(0,5));cb.bind("<<ComboboxSelected>>",lambda e:self.render_catalog())
        self.button(row,"Refresh",self.load_catalog);self.button(row,"Paste URL",self.paste);self.button(row,"GameBanana hub",lambda:webbrowser.open(gb.HUB))
        self.discover_pane=pane=ttk.Panedwindow(f,orient="horizontal");pane.pack(fill="both",expand=True)
        left=ttk.Frame(pane);detail_shell=ttk.Frame(pane,padding=(8,0));pane.add(left,weight=3);pane.add(detail_shell,weight=1)
        self.split_drag=False
        pane.bind("<Configure>",lambda e:self.fit_discover_split())
        pane.bind("<ButtonPress-1>",self.start_split_drag,add="+")
        pane.bind("<ButtonRelease-1>",self.end_split_drag,add="+")
        self.detail_canvas=tk.Canvas(detail_shell,highlightthickness=0,borderwidth=0,background=palette_for(self.appearance)["bg"],yscrollincrement=16)
        detail_scroll=ttk.Scrollbar(detail_shell,orient="vertical",command=self.detail_canvas.yview)
        detail_scroll.pack(side="right",fill="y");self.detail_canvas.pack(side="left",fill="both",expand=True)
        self.detail_canvas.configure(yscrollcommand=detail_scroll.set)
        right=ttk.Frame(self.detail_canvas,padding=(0,0,2,6));self.detail_panel=right
        self.detail_window=self.detail_canvas.create_window(0,0,window=right,anchor="nw")
        right.bind("<Configure>",lambda e:self.detail_canvas.configure(scrollregion=(0,0,max(1,e.width),max(1,e.height))))
        self.detail_canvas.bind("<Configure>",lambda e:self.fit_detail())
        style=ttk.Style(self.root);style.configure("Catalog.Treeview",rowheight=64)
        self.catalog=ttk.Treeview(left,columns=("category","likes","views"),show="tree headings",selectmode="extended",style="Catalog.Treeview")
        self.catalog.heading("#0",text="Mod");self.catalog.column("#0",width=340,minwidth=30,stretch=False)
        for k in ("category","likes","views"):
            self.catalog.heading(k,text=k.title(),anchor="w" if k=="category" else "center")
            self.catalog.column(k,width=100,minwidth=20,stretch=False,anchor="w" if k=="category" else "center")
        self.catalog_items={}
        HoverText(self.catalog,self.catalog_hover,lambda:palette_for(self.appearance))
        self.catalog.bind("<Configure>",lambda e:self.fit_catalog(),add="+")
        sb=ttk.Scrollbar(left,orient="vertical",command=self.catalog.yview);self.catalog.configure(yscrollcommand=sb.set);sb.pack(side="right",fill="y");self.catalog.pack(fill="both",expand=True)
        self.catalog.bind("<<TreeviewSelect>>",self.select_catalog)
        self.catalog.bind("<Control-a>",self.select_all_catalog)
        action=FlowRow(left);action.pack(side="top",fill="x",before=self.catalog,pady=(0,5))
        self.selection_count=tk.StringVar(value="Ctrl/Shift to select mods")
        self.button(action,"Queue selected",self.queue_selected)
        ttk.Label(action,textvariable=self.selection_count).pack(side="left",padx=5)
        nav=FlowRow(left);nav.pack(side="bottom",fill="x",before=self.catalog,pady=6)
        self.button(nav,"Previous",lambda:self.turn(-1));self.button(nav,"Next",lambda:self.turn(1))
        self.page_label=tk.StringVar(value="Page 1");ttk.Label(nav,textvariable=self.page_label).pack(side="left")
        self.detail_title=tk.StringVar(value="Select a mod")
        self.detail_title_label=ttk.Label(right,textvariable=self.detail_title,font="TVCModTitle",wraplength=325);self.detail_title_label.pack(anchor="w",fill="x")
        self.file_choice=tk.StringVar();self.file_box=ttk.Combobox(right,textvariable=self.file_choice,state="readonly");self.file_box.pack(fill="x",pady=5)
        self.detail_actions=row=ttk.Frame(right);row.pack(fill="x")
        self.download_button=ttk.Button(row,text="Download & import",style="Primary.TButton",command=lambda:self.guard(self.download_selected))
        self.original_button=ttk.Button(row,text="Original page",command=lambda:self.guard(self.open_detail))
        row.columnconfigure(0,weight=1);row.columnconfigure(1,weight=1)
        self.download_button.grid(row=0,column=0,sticky="ew",padx=(0,3))
        self.original_button.grid(row=0,column=1,sticky="ew")
        self.download_button.state(["disabled"])
        self.preview_frame=ttk.Frame(right,height=220);self.preview_frame.pack(fill="x",pady=(6,0));self.preview_frame.pack_propagate(False)
        self.preview=ttk.Label(self.preview_frame,text="No preview",anchor="center");self.preview.pack(fill="both",expand=True)
        prow=ttk.Frame(right);prow.pack(fill="x",pady=(0,4))
        ttk.Button(prow,text="‹",width=3,command=lambda:self.guard(lambda:self.preview_step(-1))).grid(row=0,column=0,sticky="w")
        self.image_count=tk.StringVar(value="0 / 0");ttk.Label(prow,textvariable=self.image_count,anchor="center").grid(row=0,column=1,sticky="ew")
        ttk.Button(prow,text="›",width=3,command=lambda:self.guard(lambda:self.preview_step(1))).grid(row=0,column=2,sticky="e")
        prow.columnconfigure(1,weight=1)
        self.preview_frame.bind("<Configure>",lambda e:self.resize_preview())
        self.meta=tk.StringVar(value="Likes, views, author, files and credits appear here.")
        self.detail_meta_label=ttk.Label(right,textvariable=self.meta,wraplength=325,justify="left")
        self.detail_meta_label.pack(anchor="w",fill="x",pady=6)
        def text_panel(label):
            ttk.Label(right,text=label,font="TVCBodyBold").pack(anchor="w",pady=(10,3))
            pal=palette_for(self.appearance)
            text=tk.Text(right,height=1,width=1,wrap="word",background=pal["panel"],foreground=pal["panel_text"],insertbackground=pal["panel_text"],relief="flat",font="TVCBody",state="disabled",padx=10,pady=8)
            text.pack(fill="x");return text
        self.desc=text_panel("Description");self.credits=text_panel("Credits & licence")
        self.detail_fit_job=None
        self.files=[];self.preview_index=0;self.preview_refs=[]
    def fit_discover_split(self):
        if self.split_drag or self.nav.get()!="Discover":return
        pane=self.discover_pane;w=pane.winfo_width()
        if w<300:return
        # Keep the screenshot's roughly 73:27 split, with a readable floor at smaller sizes.
        floor=max(units(pane,230),self.download_button.winfo_reqwidth()+units(pane,28))
        pos=max(min(units(pane,180),w//2),min(round(w*self.settings["discover_split"]/100),w-min(floor,w//2)))
        try:
            if abs(pane.sashpos(0)-pos)>2:pane.sashpos(0,pos)
        except tk.TclError:pass
    def start_split_drag(self,event):
        self.split_drag=bool(str(self.discover_pane.identify(event.x,event.y))!="")
    def end_split_drag(self,event):
        if not self.split_drag:return
        self.split_drag=False
        pane=self.discover_pane
        if pane.winfo_width()>300:
            self.settings["discover_split"]=max(40,min(80,round(100*pane.sashpos(0)/pane.winfo_width())))
            self.fit_discover_split();self.save_settings(self.settings)
    def fit_detail(self):
        width=self.detail_canvas.winfo_width()
        if width<20:return
        self.detail_canvas.itemconfigure(self.detail_window,width=width)
        for label in (self.detail_title_label,self.detail_meta_label):label.configure(wraplength=max(20,width-6))
        stacked=self.download_button.winfo_reqwidth()+self.original_button.winfo_reqwidth()+7>width
        self.download_button.grid(row=0,column=0,columnspan=2 if stacked else 1,sticky="ew",padx=0 if stacked else (0,3))
        self.original_button.grid(row=1 if stacked else 0,column=0 if stacked else 1,columnspan=2 if stacked else 1,sticky="ew",pady=(3,0) if stacked else 0)
        if self.detail_fit_job:self.root.after_cancel(self.detail_fit_job)
        self.detail_fit_job=self.root.after_idle(self.fit_detail_text)
    def fit_detail_text(self):
        self.detail_fit_job=None
        import math
        for text in (self.desc,self.credits):
            if text.winfo_width()<20:continue
            # Tk counts wrapped display pixels, including formatting and headings.
            pixels=text.count("1.0","end","update","ypixels")
            line=max(1,self.root._tvc_fonts["TVCBody"].metrics("linespace"))
            height=max(1,math.ceil((pixels[0] if isinstance(pixels,tuple) else (pixels or line))/line)+1)
            if int(text.cget("height"))!=height:text.configure(height=height)
            text.yview_moveto(0)
    def load_catalog(self):
        def fetch():
            records,meta=gb.catalog(self.page)
            previews={}
            if self.settings["thumbnails"]:
                for d in records:
                    urls=preview_urls(d)
                    if urls:
                        try:previews[d["_idRow"]]=thumbnail(urls[0],(100,55))
                        except Exception:pass
            return records,meta,previews
        def done(result):
            self.records,meta,previews=result;self.complete=bool(meta.get("_bIsComplete"));self.images={k:tk.PhotoImage(data=base64.b64encode(v)) for k,v in previews.items()}
            self.render_catalog();self.page_label.set(f"Page {self.page} • {meta.get('_nRecordCount','?')} records");self.status.set(f"Loaded {len(self.records)} mods • compatibility not verified.")
        self.run(fetch,done,"Loading GameBanana catalogue and previews...")
    def render_catalog(self):
        if not hasattr(self,"catalog"):return
        old=self.catalog.selection();self.catalog.delete(*self.catalog.get_children())
        q=self.query.get().casefold().strip()
        items=[(d,info(d)) for d in self.records]
        if q:items=[(d,x) for d,x in items if q in (x["name"]+" "+x["creator"]+" "+x["category"]).casefold()]
        sort=self.sort.get()
        if sort in ("Likes","Views"):items.sort(key=lambda item:item[1][sort.lower()] or 0,reverse=True)
        elif sort=="Name":items.sort(key=lambda item:item[1]["name"].casefold())
        self.catalog_items={str(d["_idRow"]):x for d,x in items}
        for d,x in items:
            image=self.images.get(d["_idRow"])
            args={"image":image} if image else {}
            self.catalog.insert("","end",iid=str(d["_idRow"]),text=x["name"],values=(x["category"],compact_count(x["likes"]),compact_count(x["views"])),**args)
        self.fit_catalog()
        kept=[x for x in old if self.catalog.exists(x)]
        if kept:self.catalog.selection_set(kept)
    def catalog_hover(self,event):
        ident=self.catalog.identify_row(event.y)
        x=self.catalog_items.get(ident)
        if not x:return None,None
        def exact(value):return f"{value:,}" if isinstance(value,int) else str(value) if value is not None else "Not listed"
        lines=[x["name"],"Creator: "+x["creator"],"Category: "+x["category"],"Likes: "+exact(x["likes"])+"    Views: "+exact(x["views"])]
        return ident,chr(10).join(lines)
    def fit_catalog(self):
        if not hasattr(self,"catalog_items"):return
        width=self.catalog.winfo_width()-4
        if width<80:return
        font=self.root._tvc_fonts["TVCData"];head=self.root._tvc_fonts["TVCDataBold"]
        pad=units(self.root,12)
        likes=max(head.measure("Likes"),max((font.measure(compact_count(x["likes"])) for x in self.catalog_items.values()),default=0))+pad
        views=max(head.measure("Views"),max((font.measure(compact_count(x["views"])) for x in self.catalog_items.values()),default=0))+pad
        # Keep both metrics fully visible; category and name flex in the remaining space.
        cat=min(max(head.measure("Category")+pad,round(width*.23)),max(20,width-likes-views-80))
        name=max(20,width-likes-views-cat)
        for k,n in (("#0",name),("category",cat),("likes",likes),("views",views)):self.catalog.column(k,width=n)
        for ident,x in self.catalog_items.items():
            if not self.catalog.exists(ident):continue
            image=self.images.get(int(ident))
            image_width=image.width()+units(self.root,5) if image else 0
            self.catalog.item(ident,text=fit_text(x["name"],font,max(1,name-image_width-units(self.root,24))),
                values=(fit_text(x["category"],font,max(1,cat-pad)),compact_count(x["likes"]),compact_count(x["views"])))
    def turn(self,delta):
        if delta<0 and self.page==1 or delta>0 and self.complete:return
        self.page+=delta;self.load_catalog()
    def select_catalog(self,event=None):
        selected=self.catalog.selection()
        self.selection_count.set(f"{len(selected)} selected" if selected else "Ctrl/Shift to select mods")
        self.detail_external=False
        self.pending_catalog_id=None
        if len(selected)!=1 or int(selected[0])!=self.selected or self.detail is None:
            self.download_button.state(["disabled"])
        if len(selected)==1:
            ident=int(selected[0])
            if self.busy:self.pending_catalog_id=ident
            elif ident!=self.selected or self.detail is None:self.load_detail(ident,external=False)
            elif self.files:self.download_button.state(["!disabled"])
    def select_all_catalog(self,event=None):
        self.catalog.selection_set(self.catalog.get_children());return "break"
    def queue_selected(self):
        ids=[int(x) for x in self.catalog.selection()]
        if not ids:raise ValueError("Select one or more mods first (Ctrl or Shift).")
        def fetch():
            results=[]
            for ident in ids:
                try:
                    d=gb.detail(ident)
                    results.append((d,[f for f in d.get("_aFiles",[]) if gb.eligible(f)],None))
                except Exception as e:results.append(({"_idRow":ident,"_sName":str(ident)},[],str(e)))
            return results
        self.run(fetch,self.batch_choice,"Checking selected mod archives...")
    def batch_choice(self,results):
        win=tk.Toplevel(self.root);win.title("Queue selected mods");win.transient(self.root);win.configure(bg=palette_for(self.appearance)["bg"]);win.grab_set()
        self.batch_dialog=win
        win.geometry(f"680x{min(650,self.root.winfo_screenheight()-120)}")
        body=ttk.Frame(win,padding=12);body.pack(fill="both",expand=True)
        ttk.Label(body,text="Choose one archive per mod. Imports stay disabled.",wraplength=600).pack(anchor="w",pady=6)
        area=ttk.Frame(body);area.pack(fill="both",expand=True)
        canvas=tk.Canvas(area,highlightthickness=0,background=palette_for(self.appearance)["bg"])
        scroll=ttk.Scrollbar(area,orient="vertical",command=canvas.yview);scroll.pack(side="right",fill="y")
        canvas.configure(yscrollcommand=scroll.set);canvas.pack(side="left",fill="both",expand=True)
        frame=ttk.Frame(canvas);window=canvas.create_window(0,0,window=frame,anchor="nw")
        frame.bind("<Configure>",lambda e:canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>",lambda e:canvas.itemconfigure(window,width=e.width))
        choices=[]
        for d,files,error in results:
            ttk.Label(frame,text=d["_sName"],wraplength=600).pack(anchor="w",pady=(5,0))
            if not files:
                ttk.Label(frame,text=error or "No eligible verified archives",wraplength=600).pack(anchor="w");continue
            cb=ttk.Combobox(frame,state="readonly",width=64,values=["Skip this mod"]+[f'{f["_sFile"]} ({f["_nFilesize"]/1024**2:.1f} MiB)' for f in files])
            cb.current(1 if len(files)==1 else 0);cb.pack(fill="x");choices.append((d,files,cb))
        def confirm():
            selected=[(d,files[cb.current()-1]) for d,files,cb in choices if cb.current()>0]
            if not selected:return
            try:self.add_queue(selected)
            except Exception as e:self.dialog.showerror("Queue",str(e),parent=win);return
            close_batch()
        def close_batch():
            self.batch_dialog=None;win.destroy()
        win.protocol("WM_DELETE_WINDOW",close_batch)
        actions=ttk.Frame(body);actions.pack(fill="x",pady=8)
        ttk.Button(actions,text="Start download queue",style="Primary.TButton",command=confirm).pack(side="right")
        ttk.Button(actions,text="Cancel",command=close_batch).pack(side="right",padx=5)
        win.bind("<Escape>",lambda e:close_batch());center_dialog(win,self.root)
    def paste(self):
        url=self.dialog.askstring("GameBanana","Mod page URL or ID:",parent=self.root)
        if url:self.load_detail(gb.mod_id(url))
    def load_detail(self,ident,external=True):
        self.detail_external=external;self.selected=ident;self.detail=None;self.files=[];self.file_box.configure(values=[]);self.file_choice.set("");self.download_button.state(["disabled"])
        self.detail_canvas.yview_moveto(0)
        self.detail_title.set("Loading mod information...");self.preview_bytes=None;self.preview.configure(image="",text="Loading preview");self.image_count.set("0 / 0")
        def fetch():
            d=gb.detail(ident);urls=preview_candidates(d,'original');img=None
            if urls and self.settings["thumbnails"]:
                try:img=original_preview(urls[0])
                except Exception:pass
            return d,urls,img
        def done(result):
            d,urls,img=result;self.detail=d;self.preview_refs=urls;self.preview_index=0;x=info(d)
            self.detail_title.set(x["name"]);self.meta.set(f'{x["creator"]}  •  {x["category"]}\nLikes: {x["likes"] if x["likes"] is not None else "—"}  |  Views: {x["views"] if x["views"] is not None else "—"}  |  Downloads: {x["downloads"] if x["downloads"] is not None else "—"}\nVersion: {x["version"]}\nAdded: {x["added"]}  •  Updated: {x["updated"]}')
            render_description(self.desc,d.get("_sText") or d.get("_sDescription") or "No description provided.",palette_for(self.appearance))
            self.credits.configure(state="normal");self.credits.delete("1.0","end")
            if x["license"]:self.credits.insert("end","Licence: "+x["license"]+"\n\n")
            if x["credits"]:
                # Preserve credit groups and contributor names without rendering HTML.
                def credit_text(value):
                    if isinstance(value,dict):
                        return "\n".join(str(k)+": "+credit_text(v) for k,v in value.items() if k in {"_sName","_sRole","_aAuthors","_aGroups"} or not k.startswith("_"))
                    if isinstance(value,list):return "\n".join(credit_text(v) for v in value)
                    return str(value)
                self.credits.insert("end","Credits:\n"+credit_text(x["credits"])[:4000])
            self.credits.configure(state="disabled");self.fit_detail()
            self.files=[v for v in d.get("_aFiles",[]) if gb.eligible(v)]
            self.file_box.configure(values=[f'{v["_sFile"]} ({v["_nFilesize"]/1024**2:.1f} MiB)' for v in self.files])
            if self.files:
                desired=self.pending_file_id
                index=next((i for i,f in enumerate(self.files) if f["_idRow"]==desired),0)
                self.file_box.current(index)
                if desired is not None and self.files[index]["_idRow"]!=desired:self.file_choice.set("")
            self.pending_file_id=None
            selected=self.catalog.selection()
            can_download=self.files and (self.detail_external or selected==(str(ident),))
            self.download_button.state(["!disabled"] if can_download else ["disabled"])
            if not self.files:self.file_choice.set("No eligible verified archive")
            self.show_image(img);self.status.set("Mod information loaded. Only eligible verified archives offered.")

        self.run(fetch,done,"Fetching mod details...")
    def show_image(self,img):
        self.preview_bytes=img
        self.image_count.set(f"{self.preview_index+1} / {len(self.preview_refs)}" if self.preview_refs else "0 / 0")
        if img:self.resize_preview()
        else:self.preview.configure(image="",text="Preview unavailable or disabled")
    def resize_preview(self):
        if not self.preview_bytes:return
        from PIL import Image,ImageTk,ImageOps
        import io
        width=max(1,self.preview_frame.winfo_width())
        with Image.open(io.BytesIO(self.preview_bytes)) as source:
            ow,oh=ImageOps.exif_transpose(source).size
        height=max(60,min(int(width*oh/ow),600))
        if int(self.preview_frame.cget("height"))!=height:self.preview_frame.configure(height=height)
        size=(width,height)
        if getattr(self,"preview_size",None)==size and getattr(self,"shown_bytes",None) is self.preview_bytes:return
        self.preview_size=size;self.shown_bytes=self.preview_bytes
        with Image.open(io.BytesIO(self.preview_bytes)) as im:
            self.preview_source_size=im.size
            fitted=ImageOps.contain(ImageOps.exif_transpose(im).convert('RGB'),size,Image.Resampling.LANCZOS)
            self.large_image=ImageTk.PhotoImage(fitted)
        self.preview.configure(image=self.large_image,text="")
    def preview_step(self,delta):
        if not self.preview_refs or not self.settings["thumbnails"]:return
        self.preview_index=(self.preview_index+delta)%len(self.preview_refs)
        self.run(lambda:original_preview(self.preview_refs[self.preview_index]),lambda v:(self.show_image(v),self.status.set(f"Screenshot {self.preview_index+1}/{len(self.preview_refs)}")),"Loading screenshot...")
    def open_detail(self):
        if self.selected:webbrowser.open(f"https://gamebanana.com/mods/{self.selected}")
    def make_downloads(self):
        f=self.pages["Downloads"];self.heading(f,"Downloads","Track incoming downloads and import issues. Completed archives live in the mod library.")
        top=FlowRow(f);top.pack(fill="x",pady=(0,6))
        self.download_filter=tk.StringVar(value="Active & attention")
        ttk.Label(top,text="Show").pack(side="left")
        box=ttk.Combobox(top,textvariable=self.download_filter,state="readonly",width=18,values=("Active & attention","Completed","All downloads"));box.pack(side="left")
        box.bind("<<ComboboxSelected>>",lambda e:self.refresh_downloads())
        self.download_summary=tk.StringVar()
        ttk.Label(top,textvariable=self.download_summary,style="Muted.TLabel").pack(side="left")
        row=FlowRow(f);row.pack(fill="x",pady=4)
        ttk.Button(row,text="Resume queue",command=self.resume_queue).pack(side="left")
        ttk.Button(row,text="Pause queue",command=self.pause_queue).pack(side="left")
        self.button(row,"Open incoming downloads",lambda:os.startfile(self.store.root))
        self.download_progress=ttk.Progressbar(f,mode="determinate");self.download_progress.pack(fill="x",pady=(2,8))
        row=FlowRow(f);row.pack(side="bottom",fill="x",pady=6)
        self.archive_buttons={}
        for title,fn in (("Retry download",self.retry_download),("Inspect archive",self.inspect_download),("Retry auto import",lambda:self.retry_import(False)),("Map asset directory",lambda:self.retry_import(True)),("Locate archive",self.locate_archive),("Open archive folder",self.open_archive_folder)):
            self.archive_buttons[title]=self.button(row,title,fn)
        self.download_empty=ttk.Label(f,text="No active downloads. Find mods in Discover, or view completed history above.",style="Muted.TLabel",wraplength=500)
        self.download_empty.pack(side="bottom",fill="x",pady=4);wrap_label(self.download_empty)
        area=ttk.Frame(f);area.pack(fill="both",expand=True)
        self.downloads=ttk.Treeview(area,columns=("file","state","size"),show="headings",selectmode="browse")
        for k,label in (("file","Mod / archive"),("state","Status"),("size","Size")):
            self.downloads.heading(k,text=label);self.downloads.column(k,width=100,minwidth=20,stretch=False,anchor="e" if k=="size" else "w")
        sb=ttk.Scrollbar(area,orient="vertical",command=self.downloads.yview);sb.pack(side="right",fill="y")
        self.downloads.configure(yscrollcommand=sb.set);self.downloads.pack(fill="both",expand=True)
        self.downloads.bind("<Configure>",lambda e:self.fit_downloads())
        self.downloads.bind("<<TreeviewSelect>>",self.download_selection)
        self.configure_download_tags()
    def configure_download_tags(self):
        import tkinter.font as tkfont
        pal=palette_for(self.appearance)
        if not hasattr(self,"missing_font"):
            self.missing_font=tkfont.Font(root=self.root,name="TVCMissing")
        self.missing_font.configure(**{**self.root._tvc_fonts["TVCData"].actual(),"overstrike":True})
        for tag,hue in (("completed","#36C98A"),("failed","#EF6666"),("attention","#E2AE52"),("missing",mix(pal["panel"],pal["panel_text"],.60))):
            self.downloads.tag_configure(tag,foreground=readable_hue(hue,pal["panel"]))
        self.downloads.tag_configure("missing",font="TVCMissing")
    def download_status(self,row):
        if row["id"] in self.download_missing:return "Missing archive"
        return row["status"]
    def download_tag(self,row):
        if row["id"] in self.download_missing:return "missing"
        if download_group(row["status"])=="completed":return "completed"
        if any(word in row["status"].lower() for word in ("failed","cancel","interrupt")):return "failed"
        return "attention" if download_group(row["status"])=="attention" else "active"
    def watch_archives(self):
        try:
            if self.nav.get()=="Downloads" and not self.busy and not self.root.grab_current():
                current={r["id"] for r in self.store.rows if self.store.missing(r)}
                if current!=self.download_missing:self.refresh_downloads()
        finally:self.root.after(3000,self.watch_archives)
    def fit_downloads(self):
        width=self.downloads.winfo_width()-4
        if width<80:return
        font=self.root._tvc_fonts["TVCData"];pad=units(self.root,12)
        size=max(font.measure("9999.9 MiB")+pad,units(self.root,70))
        state=min(max(units(self.root,120),max((font.measure(self.download_status(r)) for r in self.store.rows),default=0)+pad),width//2)
        name=max(20,width-state-size)
        for k,n in (("file",name),("state",state),("size",size)):self.downloads.column(k,width=n)
        for r in self.store.rows:
            if self.downloads.exists(r["id"]):
                self.downloads.item(r["id"],values=(fit_text(r.get("name") or r["filename"],font,name-pad),fit_text(self.download_status(r),font,state-pad),f'{r["size"]/1024**2:.1f} MiB'))
    def refresh_downloads(self):
        selected=self.downloads.selection()
        self.downloads.delete(*self.downloads.get_children())
        groups={"active":[],"attention":[],"completed":[]}
        self.download_missing={r["id"] for r in self.store.rows if self.store.missing(r)}
        self.missing_prompted.intersection_update(self.download_missing)
        for row in self.store.rows:groups["attention" if row["id"] in self.download_missing else download_group(row["status"])].append(row)
        self.download_summary.set(f'{len(groups["active"])} active  |  {len(groups["attention"])} need attention  |  {len(groups["completed"])} completed')
        mode=self.download_filter.get()
        visible=groups["active"]+groups["attention"] if mode=="Active & attention" else groups["completed"] if mode=="Completed" else groups["active"]+groups["attention"]+groups["completed"]
        for row in visible:self.downloads.insert("","end",iid=row["id"],values=(row.get("name") or row["filename"],self.download_status(row),f'{row["size"]/1024**2:.1f} MiB'),tags=(self.download_tag(row),))
        self.download_empty.configure(text="" if visible else ("No completed downloads yet." if mode=="Completed" else "Nothing to do here. Browse mods in Discover or view completed history above."))
        if selected and self.downloads.exists(selected[0]):self.downloads.selection_set(selected[0])
        self.fit_downloads();self.update_download_actions()
    def update_download_actions(self):
        row=self.selected_download()
        available=bool(row and self.store.path(row).is_file())
        attention=bool(row and download_group(row["status"])=="attention")
        missing=bool(row and self.store.missing(row))
        for name,button in self.archive_buttons.items():
            if name=="Open archive folder":enabled=bool(row and self.store.path(row).parent.is_dir())
            elif name=="Locate archive":enabled=missing
            elif name=="Inspect archive":enabled=available
            elif name=="Retry download":enabled=bool(row and row["status"] in {"Interrupted","Download failed"})
            else:enabled=available and attention and not missing
            button.state(["!disabled"] if enabled else ["disabled"])
    def download_selection(self,event=None):
        self.update_download_actions()
        row=self.selected_download()
        if not row or not self.store.missing(row) or not self.settings["missing_archive_prompts"]:return
        if row["id"] in self.missing_prompted or self.busy or self.nav.get()!="Downloads" or self.root.grab_current():return
        self.missing_prompted.add(row["id"])
        if self.dialog.askyesno("Missing archive","The saved archive for "+row["filename"]+" is missing. Locate it now? The imported mod is unaffected. You can disable this prompt in Settings > General.",parent=self.root):
            self.guard(self.locate_archive)
    def open_archive_folder(self):
        row=self.selected_download()
        if row:os.startfile(self.store.path(row).parent)
    def locate_archive(self):
        row=self.selected_download()
        if not row or not self.store.missing(row):return
        path=filedialog.askopenfilename(parent=self.root,title="Locate "+row["filename"],filetypes=[("Mod archives","*.zip *.rar *.7z"),("All files","*.*")])
        if not path:return
        def done(_):
            self.refresh_downloads()
            self.status.set("Verified archive restored. Installed mods unchanged.")
        self.run(lambda:self.store.restore(row,path),done,"Verifying and restoring archive...")
    def selected_download(self):
        ids=self.downloads.selection()
        return next((x for x in self.store.rows if ids and x["id"]==ids[0]),None)
    def inspect_download(self):
        row=self.selected_download()
        if not row:return
        def done(value):
            self.dialog.showinfo(row["filename"],value,parent=self.root);self.status.set("Archive inspected.")
        self.run(lambda:self.store.inspect(row),done,"Inspecting verified archive...")
    def import_download(self,row,prefix=None):
        def work():
            try:return self.store.import_row(row,self.m,prefix),None
            except Exception as e:return None,str(e)
        def done(result):
            p,error=result
            try:
                if error:raise ValueError(error)
                if row.get("update_of"):
                    overlaps=audit.overlap(self.m,row["update_of"],p["id"])
                    if overlaps and not self.dialog.askyesno("New update conflicts","This update adds overlapping replacements:\n\n"+"\n".join(overlaps)+"\n\nReplace the old package in profiles anyway? No keeps both packages, with the new one disabled.",parent=self.root):
                        row["status"]="Update retained (disabled)";self.store.save();return
                    activate_update(self.m,row["update_of"],p["id"])
                    row["status"]="Updated; apply pending";self.store.save();self.update_results.pop(row["update_of"],None)
                    self.status.set("Update imported. Previous package retained; Save & Apply to deploy.")
                else:self.status.set("Imported "+p["name"]+" (disabled)")
            except Exception as e:
                row["status"]="Needs mapping / import review";row["error"]=str(e);self.store.save()
                self.status.set("Archive retained. Inspect or map it in Downloads: "+str(e));self.finish_progress(False)
            finally:self.compat_results=audit.scan(self.m);self.refresh_library();self.refresh_downloads()
        self.run(work,done,"Verifying and importing "+row["filename"])
    def retry_import(self,manual):
        row=self.selected_download()
        if not row:return
        if row.get("package_id") and any(p["id"]==row["package_id"] for p in self.m.state["packs"]):raise ValueError("Archive is already imported")
        prefix=None
        if manual:
            prefix=self.dialog.askstring("Map archive","Enter the exact disc directory from the mod instructions, e.g. fpack/chr/rol. Files must already exist there.",parent=self.root)
            if not prefix:return
            if not self.dialog.askyesno("Confirm mapping","Map all non-document payload files by filename into "+prefix+"? Nothing is deployed yet.",parent=self.root):return
        self.import_download(row,prefix)
    def download_selected(self):
        i=self.file_box.current()
        if not self.detail or i<0 or i>=len(self.files) or (not self.detail_external and self.catalog.selection()!=(str(self.selected),)):
            raise ValueError("Select a mod and an eligible archive, or use Queue selected.")
        file=self.files[i];d=self.detail
        if self.dialog.askyesno("Download mod",f'Download {file["_sFile"]}? Imported mods stay disabled.',parent=self.root):
            self.add_queue([(d,file)])
    def add_queue(self,selected):
        added=0
        for d,file in selected:
            if not gb.eligible(file):continue
            if d.get("_update_of") and any(r.get("update_of")==d["_update_of"] and r["status"] in {"Queued","Downloading","Downloaded","Needs mapping / import review"} for r in self.store.rows):continue
            duplicate=next((x for x in self.store.rows if x["file_id"]==file["_idRow"] and x["md5"]==file["_sMd5Checksum"] and (x["status"] in {"Queued","Downloading"} or self.store.path(x).exists())),None)
            if duplicate:continue
            row=self.store.add(file,d,status="Queued")
            added+=1
        self.refresh_downloads();self.show("Downloads")
        self.queue_running=self.queue_running or added>0
        self.status.set(f"{added} archive(s) queued. Existing downloads were not duplicated.")
    def retry_download(self):
        row=self.selected_download()
        if not row or row["status"] not in {"Interrupted","Download failed"}:raise ValueError("Select an interrupted or failed download.")
        path=self.store.path(row)
        if path.exists():
            try:self.store.verified(row)
            except ValueError:
                import uuid
                path.rename(path.with_name(path.name+".incomplete-"+uuid.uuid4().hex))
            else:
                self.import_download(row);return
        row["status"]="Queued";self.store.save();self.refresh_downloads();self.resume_queue()
    def resume_queue(self):
        self.queue_running=True;self.status.set("Queue resumed.")
    def pause_queue(self):
        self.queue_running=False;self.status.set("Queue paused after the current archive.")
    def poll_queue(self):
        try:
            if self.queue_running and not self.busy and self.batch_dialog is None and not self.root.grab_current():
                row=next((r for r in self.store.rows if r["status"]=="Queued"),None)
                if row is None:
                    self.queue_running=False
                    self.status.set("Queue complete. Review imported, failed or unmapped archives in Downloads.")
                else:
                    self.start_queued(row)
        finally:self.root.after(350,self.poll_queue)
    def start_queued(self,row):
        self.active_download=row;row["status"]="Downloading";self.store.save();self.refresh_downloads()
        self.download_progress["value"]=0
        def fetch():
            d=gb.detail(row["mod_id"])
            f=next((f for f in d.get("_aFiles",[]) if gb.eligible(f) and f["_idRow"]==row["file_id"] and f["_sMd5Checksum"].lower()==row["md5"].lower() and f["_nFilesize"]==row["size"]),None)
            if f is None:raise ValueError("Archive changed or is unavailable; select it again.")
            return gb.download(f,self.store.path(row),progress=lambda n,t:self.jobs.put(("progress",None,(n,t))))
        def done(path):
            self.active_download=None;row["status"]="Downloaded";self.store.save();self.download_progress["value"]=100
            self.import_download(row)
        self.run(fetch,done,"Downloading "+row["filename"])
    def poll_inbox(self):
        if not self.busy and self.batch_dialog is None and not self.root.grab_current():
            inbox=self.m.data/"inbox"
            for p in sorted(inbox.glob("*.json"))[:1]:
                try:
                    raw=json.loads(p.read_text(encoding="utf-8"))
                    ident=raw["mod_id"];file=raw.get("file_id")
                    if type(ident) is not int or not 0<ident<10**10 or (file is not None and (type(file) is not int or not 0<file<10**12)):raise ValueError("Invalid install request")
                    p.unlink()
                    self.pending_file_id=file
                    for f in self.pages.values():f.pack_forget()
                    self.pages["Discover"].pack(fill="both",expand=True);self.nav.set("Discover")
                    for k,b in self.buttons.items():b.configure(text=k,style="Active.TVCNav.TButton" if k=="Discover" else "TVCNav.TButton")
                    self.load_detail(ident)
                except Exception as e:
                    p.unlink(missing_ok=True);self.status.set("Rejected install request: "+str(e))
        self.root.after(800,self.poll_inbox)
    def make_settings(self):
        f=self.pages["Settings"];self.heading(f,"Settings","Manager preferences and installation diagnostics.")
        region=ttk.Frame(f);region.pack(fill="both",expand=True)
        region.columnconfigure(0,weight=1);region.rowconfigure(0,weight=1)
        region.rowconfigure(0,weight=0);region.rowconfigure(1,weight=1)
        self.settings_tabs=FlowRow(region);self.settings_tabs.grid(row=0,column=0,sticky="ew",pady=(0,6))
        self.settings_sections={};self.settings_tab_buttons={}
        for title in ("General","Appearance","Skins","Updates","Advanced"):
            b=ttk.Button(self.settings_tabs,text=title,command=lambda n=title:self.show_settings_section(n));b.pack(side="left");self.settings_tab_buttons[title]=b
        area=ttk.Frame(region);area.grid(row=1,column=0,sticky="nsew")
        self.pref_footer=ttk.Frame(region,style="PreferenceFooter.TFrame",padding=(6,4))
        self.pref_footer.grid(row=2,column=0,sticky="ew")
        self.pref_save=ttk.Button(self.pref_footer,text="Save preferences",style="Preference.TButton",command=lambda:self.guard(self.save_prefs))
        self.pref_save.pack(side="right",padx=(4,0))
        self.pref_state=tk.StringVar(value="Preferences")
        ttk.Label(self.pref_footer,textvariable=self.pref_state,style="PreferenceFooter.TLabel").pack(side="left",padx=(2,0))
        self.settings_canvas=tk.Canvas(area,highlightthickness=0,background=palette_for(self.appearance)["bg"])
        scroll=ttk.Scrollbar(area,orient="vertical",command=self.settings_canvas.yview);scroll.pack(side="right",fill="y")
        self.settings_canvas.configure(yscrollcommand=scroll.set,yscrollincrement=16);self.settings_canvas.pack(side="left",fill="both",expand=True)
        f=ttk.Frame(self.settings_canvas)
        wid=self.settings_canvas.create_window(0,0,window=f,anchor="nw")
        f.bind("<Configure>",lambda e:self.settings_canvas.configure(scrollregion=(0,0,max(1,e.width),max(1,e.height))))
        self.settings_canvas.bind("<Configure>",lambda e:self.settings_canvas.itemconfigure(wid,width=e.width))
        def scroll_settings(e):
            if self.nav.get()=="Settings":self.settings_canvas.yview_scroll(-int(e.delta/120),"units")
        # Global hover-aware routing handles canvas and all descendant widgets.
        self.settings_sections={n:ttk.Frame(f) for n in self.settings_tab_buttons}
        general=ttk.Frame(self.settings_sections["General"],padding=units(f,6));general.pack(fill="x",pady=5)
        appearance=ttk.Frame(self.settings_sections["Appearance"],padding=units(f,6));appearance.pack(fill="x",pady=5)
        self.pref={};self.settings_checks=[]
        for k,label in [("thumbnails","Show GameBanana thumbnails and screenshots"),("confirm_apply","Confirm before deploying changes"),("auto_updates","Automatically check installed mods for updates"),("missing_archive_prompts","Prompt to locate missing download archives")]:
            v=tk.BooleanVar(value=self.settings[k]);self.pref[k]=v
            check=ttk.Checkbutton(general,text=label,variable=v,style="Uniform.TCheckbutton",compound="left")
            check.variable=v;self.settings_checks.append(check)
            v.trace_add("write",lambda *_,c=check:c.configure(image=self.checkbox_images[bool(c.variable.get())]))
            check.pack(anchor="w",pady=units(f,3))
        self.update_settings_checks()
        for key,label,choices in (("on_close","When closing the window",("Close manager","Minimise")),("after_play","After Save & Play",("Keep open","Minimise","Close manager"))):
            row=FlowRow(general);row.pack(fill="x",pady=4)
            ttk.Label(row,text=label,width=26).pack(side="left")
            v=tk.StringVar(value=self.settings[key]);self.pref[key]=v
            ttk.Combobox(row,textvariable=v,values=choices,state="readonly",width=20).pack(side="left")
        row=FlowRow(general);row.pack(fill="x",pady=4)
        ttk.Label(row,text="Start page").pack(side="left",padx=(0,10))
        v=tk.StringVar(value=self.settings["start_page"]);self.pref["start_page"]=v;ttk.Combobox(row,textvariable=v,values=["Library","Discover","Downloads","Settings"],state="readonly",width=14).pack(side="left")
        row=FlowRow(general);row.pack(fill="x",pady=4)
        ttk.Label(row,text="Default catalogue sort").pack(side="left")
        v=tk.StringVar(value=self.settings["sort"]);self.pref["sort"]=v;ttk.Combobox(row,textvariable=v,values=["Newest","Likes","Views","Name"],state="readonly",width=12).pack(side="left")
        row=FlowRow(appearance);row.pack(fill="x",pady=4)
        ttk.Label(row,text="Typography").pack(side="left",padx=(0,10))
        v=tk.StringVar(value=self.settings["typography"]);self.pref["typography"]=v
        cb=ttk.Combobox(row,textvariable=v,values=list(PRESETS),state="readonly",width=23);cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>",lambda e:self.preview_typography())
        ttk.Button(row,text="Previous",command=lambda:self.rotate_typography(-1)).pack(side="left",padx=3)
        ttk.Button(row,text="Next",command=lambda:self.rotate_typography(1)).pack(side="left",padx=3)
        row=FlowRow(appearance);row.pack(fill="x",pady=4)
        ttk.Label(row,text="Font size").pack(side="left",padx=(0,10))
        self.pref["font_scale"]=tk.IntVar(value=self.settings["font_scale"])
        self.scale_note=tk.StringVar(value=str(self.settings["font_scale"])+"%")
        ttk.Button(row,text="−",command=lambda:self.adjust_font_scale(-5)).pack(side="left")
        ttk.Label(row,textvariable=self.scale_note,width=7,anchor="center").pack(side="left")
        ttk.Button(row,text="+",command=lambda:self.adjust_font_scale(5)).pack(side="left")
        ttk.Button(row,text="Reset",command=lambda:self.set_font_scale(110)).pack(side="left",padx=6)
        self.type_note=tk.StringVar()
        ttk.Label(appearance,textvariable=self.type_note,wraplength=650).pack(anchor="w")
        ttk.Separator(appearance).pack(fill="x",pady=units(f,8))
        ttk.Label(appearance,text="Colour theme",font="TVCBodyBold").pack(anchor="w",pady=(0,5))
        self.theme_choice=tk.StringVar(value=self.settings["theme"]);self.theme_tiles={}
        tiles=ttk.Frame(appearance);tiles.pack(fill="x");self.theme_grid=tiles
        for i,(name,(bg,panel,accent)) in enumerate(BASE.items()):
            tile=ttk.Frame(tiles,padding=3);tile.grid(row=i//4,column=i%4,sticky="ew");tiles.columnconfigure(i%4,weight=1)
            swatch=tk.Canvas(tile,height=20,width=54,bg=bg,highlightthickness=1,highlightbackground=panel)
            swatch.create_rectangle(5,4,49,16,fill=panel,outline=panel);swatch.create_rectangle(10,7,34,13,fill=accent,outline=accent)
            swatch.pack(fill="x");swatch.bind("<Button-1>",lambda e,n=name:self.select_theme(n))
            button=ttk.Button(tile,text=name,style="Theme"+name+".TButton",command=lambda n=name:self.select_theme(n))
            button.pack(fill="x");self.theme_tiles[name]=(button,swatch)
        tiles.bind("<Configure>",lambda e:self.fit_theme_tiles(),add="+")
        self.custom_toggle=ttk.Button(appearance,text="Edit custom colours",command=self.toggle_custom_colours);self.custom_toggle.pack(anchor="w",pady=5)
        self.custom_panel=ttk.Frame(appearance)
        self.custom_open=False
        self.custom_vars={};self.custom_swatch={}
        for key,label in (("bg","Background"),("panel","Panels"),("accent","Accent")):
            row=FlowRow(self.custom_panel);row.pack(fill="x",pady=2)
            ttk.Label(row,text=label,width=12).pack(side="left")
            v=tk.StringVar(value=self.settings["custom_colors"][key]);self.custom_vars[key]=v
            ttk.Entry(row,textvariable=v,width=12).pack(side="left",padx=3)
            sw=tk.Canvas(row,width=26,height=18,highlightthickness=0,background=v.get());sw.pack(side="left",padx=3);self.custom_swatch[key]=sw
            ttk.Button(row,text="Pick colour",command=lambda k=key:self.pick_color(k)).pack(side="left",padx=3)
            v.trace_add("write",lambda *_:self.custom_preview())
        self.theme_note=tk.StringVar(value="Click a theme to preview it. Save preferences to keep it.")
        ttk.Label(appearance,textvariable=self.theme_note,wraplength=520).pack(anchor="w",pady=5)
        row=FlowRow(appearance);row.pack(fill="x")
        self.button(row,"Cancel preview",self.cancel_theme);self.button(row,"Reset colours",self.reset_theme)
        self.button(general,"Reset column widths",self.reset_widths)
        skins=ttk.Frame(self.settings_sections["Skins"],padding=units(f,6));skins.pack(fill="x",pady=5)
        ttk.Label(skins,text="Share and install declarative colour palettes (.tvcskin JSON). No scripts, executable files or game assets.",wraplength=560).pack(anchor="w",fill="x")
        self.skin_choice=tk.StringVar()
        self.skin_box=ttk.Combobox(skins,textvariable=self.skin_choice,values=sorted(self.skins),state="readonly")
        self.skin_box.pack(fill="x",pady=5);self.skin_box.bind("<<ComboboxSelected>>",lambda e:self.preview_skin())
        row=FlowRow(skins);row.pack(fill="x")
        self.button(row,"Import skin",self.import_skin);self.button(row,"Export palette",self.export_skin)
        self.button(row,"Remove skin",self.remove_skin)
        updates=ttk.Frame(self.settings_sections["Updates"],padding=units(f,6));updates.pack(fill="x",pady=5)
        ttk.Label(updates,text="Stable: final releases. Beta: previews and release candidates. Developer: experimental builds. Updates are reviewed before installation.",wraplength=560).pack(anchor="w",fill="x")
        v=tk.StringVar(value=self.settings["release_channel"]);self.pref["release_channel"]=v
        row=FlowRow(updates);row.pack(fill="x",pady=5)
        ttk.Combobox(row,textvariable=v,values=CHANNELS,state="readonly",width=15).pack(side="left",padx=(0,6))
        self.button(row,"Check manager updates",self.manager_updates)
        self.dev_note=tk.StringVar(value="")
        ttk.Label(updates,textvariable=self.dev_note,wraplength=560).pack(anchor="w")
        v.trace_add("write",lambda *_:self.refresh_channel_note());self.refresh_channel_note()
        paths=ttk.LabelFrame(self.settings_sections["Advanced"],text="Paths & installation",padding=12);paths.pack(fill="x",pady=5)
        for label,path in [("Game",self.m.game),("Mod library",self.m.packages),("Incoming downloads and history",self.store.root),("Manager data",self.m.data)]:
            ttk.Label(paths,text=label,font="TVCBodyBold").pack(anchor="w")
            path_label=ttk.Label(paths,text=str(path),wraplength=570);path_label.pack(fill="x",anchor="w")
            row=FlowRow(paths);row.pack(fill="x",pady=(0,5))
            self.button(row,"Open folder",lambda p=path:os.startfile(p),side="right")
        row=FlowRow(paths);row.pack(fill="x")
        self.button(row,"Detect installations",self.detect);self.button(row,"Choose game folder",self.choose_game)
        diag=ttk.LabelFrame(self.settings_sections["Advanced"],text="Safety & diagnostics",padding=12);diag.pack(fill="x",pady=5)
        ttk.Label(diag,text=f"Archive engine: {'7-Zip detected' if sevenzip() else 'ZIP only; install 7-Zip for RAR/7z'}\nTheme: eight presets and custom colours\nOnline play: use matching asset sets or vanilla.",justify="left").pack(anchor="w",pady=3)
        row=FlowRow(diag);row.pack(fill="x",pady=3)
        self.button(row,"Recover deployment",lambda:self.status.set("; ".join(self.m.recover_pending()) or "No pending recovery"))
        self.button(row,"Check conflicts",self.conflicts)
        self.button(row,"Register 1-click links",lambda:self.status.set(register_protocol()))
        for explanation in ("Recover deployment: repairs interrupted deployment transactions; does not remove unrelated files.","Check conflicts: identifies enabled packages replacing the same asset.","Register 1-click links: registers the custom Windows install-link protocol. Website support must be configured separately."):
            ttk.Label(diag,text=explanation,wraplength=560,justify="left").pack(anchor="w",fill="x",pady=2)
        ttk.Separator(diag).pack(fill="x",pady=units(f,8))
        v=tk.BooleanVar(value=self.settings["local_diagnostics"]);self.pref["local_diagnostics"]=v
        check=ttk.Checkbutton(diag,text="Record local diagnostic events",variable=v,style="Uniform.TCheckbutton",compound="left")
        check.variable=v;self.settings_checks.append(check)
        v.trace_add("write",lambda *_,c=check:c.configure(image=self.checkbox_images[bool(c.variable.get())]))
        check.pack(anchor="w",pady=units(f,3));self.update_settings_checks()
        ttk.Label(diag,text="Optional local operation outcomes and timings. No account IDs, mod names, paths or uploads in the event log.",wraplength=560).pack(fill="x",anchor="w")
        self.button(diag,"Open diagnostics",self.open_diagnostics)
        def wrap_notes(parent):
            for child in parent.winfo_children():
                if isinstance(child,ttk.Label) and int(child.cget("wraplength") or 0) and not isinstance(parent,FlowRow):
                    child.pack_configure(fill="x");wrap_label(child)
                wrap_notes(child)
        wrap_notes(f)
        for v in self.pref.values():v.trace_add("write",lambda *_:self.update_preference_state())
        self.show_settings_section("General")
        if self.settings["theme"]=="Custom":self.toggle_custom_colours()
    def show_settings_section(self,name):
        for key,frame in self.settings_sections.items():
            frame.pack_forget()
            self.settings_tab_buttons[key].configure(style="Active.TVCNav.TButton" if key==name else "TButton")
        self.settings_sections[name].pack(fill="x",expand=True)
        self.settings_section=name
        self.settings_canvas.yview_moveto(0)
        self.refresh_flows(self.settings_sections[name])
    def toggle_custom_colours(self):
        self.custom_open=not self.custom_open
        if self.custom_open:self.custom_panel.pack(fill="x",after=self.custom_toggle)
        else:self.custom_panel.pack_forget()
        self.custom_toggle.configure(text="Hide custom colours" if self.custom_open else "Edit custom colours")
        self.refresh_flows(self.custom_panel)
    def fit_theme_tiles(self):
        grid=self.theme_grid
        width=grid.winfo_width()
        if width<20:return
        need=max(b.winfo_reqwidth()+units(grid,12) for b,_ in self.theme_tiles.values())
        cols=max(1,min(4,width//max(1,need)))
        if getattr(self,"theme_columns",None)==cols:return
        self.theme_columns=cols
        for j in range(4):grid.columnconfigure(j,weight=1 if j<cols else 0)
        for i,(b,_) in enumerate(self.theme_tiles.values()):b.master.grid(row=i//cols,column=i%cols,sticky="ew")
    def update_preference_state(self):
        if not hasattr(self,"pref_state") or not hasattr(self,"pref"):return
        changed=any(v.get()!=self.settings.get(k) for k,v in self.pref.items())
        changed=changed or self.appearance.get("theme")!=self.settings.get("theme") or self.appearance.get("custom_colors")!=self.settings.get("custom_colors")
        self.pref_state.set("Unsaved changes" if changed else "Preferences saved")

    def adjust_font_scale(self,step):
        self.set_font_scale(self.pref["font_scale"].get()+step)
    def set_font_scale(self,value):
        self.pref["font_scale"].set(normalize_scale(value));self.preview_typography()
    def preview_typography(self):
        self.active_typography=self.pref["typography"].get()
        scale=self.pref["font_scale"].get()
        missing=apply_fonts(self.root,self.active_typography,scale)
        self.scale_note.set(str(scale)+"%")
        self.refresh_flows(self.root)
        if hasattr(self,"theme_grid"):
            self.theme_columns=None;self.root.after_idle(self.fit_theme_tiles)
        if hasattr(self,"library"):
            self.checkbox_images=self.make_checkboxes();self.refresh_library()
            if hasattr(self,"settings_checks"):self.update_settings_checks()
        self.update_preference_state()
        # Measure the actual font rather than reserve a three-character number field.
        number=self.root._tvc_fonts["TVCModTitle"].measure("999")
        label=self.root._tvc_fonts["TVCBody"].measure("Imported")
        self.sidebar.configure(width=max(units(self.root,110),number+label+units(self.root,30)))
        if hasattr(self,"detail_canvas"):
            self.root.after_idle(self.fit_discover_split);self.root.after_idle(self.fit_detail);self.root.after_idle(self.fit_catalog)
        if hasattr(self,"downloads"):
            self.configure_download_tags();self.root.after_idle(self.fit_downloads)
        for fit in self.heading_fits:self.root.after_idle(fit)
        h,n,b,d=PRESETS[self.active_typography]
        self.type_note.set(f"Headings: {h} | Navigation: {n} | Body: {b} | Data: {d}"+(" (Fallback: "+", ".join(sorted(missing))+")" if missing else ""))
        if self.nav.get()=="Settings":self.status.set("Typography preview active. Save preferences to keep it.")
    def rotate_typography(self,step):
        names=list(PRESETS);i=names.index(self.pref["typography"].get())
        self.pref["typography"].set(names[(i+step)%len(names)]);self.preview_typography()
    def save_prefs(self):
        if not self.preview_theme():return
        pending=dict(self.settings)
        for k,v in self.pref.items():pending[k]=v.get()
        pending["theme"]=self.appearance["theme"]
        pending["custom_colors"]=dict(self.appearance["custom_colors"])
        self.begin_progress("Saving preferences…")
        try:self.save_settings(pending)
        except Exception:self.finish_progress(False);raise
        self.settings.update(pending);self.sort.set(self.settings["sort"]);self.apply_theme()
        self.theme_note.set("Theme and preferences saved.");self.update_preference_state()
        if not self.settings["thumbnails"]:self.images.clear();self.preview_bytes=None;self.preview.configure(image="",text="Preview disabled")
        self.render_catalog();self.status.set("Preferences saved.");self.finish_progress()
    def select_theme(self,name):
        self.theme_choice.set(name)
        self.preview_theme()
    def custom_preview(self):
        if len(self.custom_vars)!=3:return
        self.theme_choice.set("Custom");self.preview_theme()
    def pick_color(self,key):
        value=choose_color(self.root,palette_for(self.appearance),self.custom_vars[key].get(),"Choose "+key+" colour")
        if value:self.custom_vars[key].set(value)
    def save_skins(self):
        from manager import atomic_json
        atomic_json(self.skins_path,list(self.skins.values()))
        self.skin_box.configure(values=sorted(self.skins))
    def import_skin(self):
        path=filedialog.askopenfilename(parent=self.root,filetypes=[("TVC UI skin","*.tvcskin *.json"),("All files","*.*")])
        if not path:return
        skin=read_skin(path);name=skin["name"]
        if name in self.skins and not self.dialog.askyesno("Replace skin",f"Replace saved skin {name}?",parent=self.root):return
        if name not in self.skins and len(self.skins)>=100:raise ValueError("Skin library limit reached")
        self.skins[name]=skin;self.save_skins();self.skin_choice.set(name);self.preview_skin()
    def preview_skin(self):
        skin=self.skins.get(self.skin_choice.get())
        if not skin:return
        for k,value in skin["colors"].items():self.custom_vars[k].set(value)
        self.select_theme("Custom");self.theme_note.set(skin["name"]+" preview — Save preferences to keep it.")
    def export_skin(self):
        from manager import atomic_json
        name=self.dialog.askstring("Export skin","Name for this colour palette:",parent=self.root)
        if not name:return
        pal=palette_for(self.appearance)
        skin=validate_skin({"schema":1,"name":name,"colors":{k:pal[k] for k in ("bg","panel","accent")}})
        path=filedialog.asksaveasfilename(parent=self.root,defaultextension=".tvcskin",initialfile=name+".tvcskin",filetypes=[("TVC UI skin","*.tvcskin")])
        if path:atomic_json(Path(path),skin);self.status.set("Skin exported.")
    def remove_skin(self):
        name=self.skin_choice.get()
        if name in self.skins and self.dialog.askyesno("Remove skin",f"Remove saved skin {name}? Your active colours are unchanged.",parent=self.root):
            del self.skins[name];self.skin_choice.set("");self.save_skins()
    def refresh_channel_note(self):
        channel=self.pref["release_channel"].get()
        self.dev_note.set("Developer channel: experimental builds may be incomplete. Deployment safeguards remain active." if channel=="Developer" else "Release channel: "+channel)
    def manager_updates(self):
        channel=self.pref["release_channel"].get()
        def done(tags):
            self.dialog.showinfo("Manager updates",("Available releases: "+", ".join(tags)) if tags else "No newer eligible release found.",parent=self.root)
        self.run(lambda:check_releases(channel,self.version),done,"Checking "+channel+" manager releases...")
    def preview_theme(self):
        name=self.theme_choice.get();colors={k:v.get() for k,v in self.custom_vars.items()}
        for k,value in colors.items():
            if valid(value):self.custom_swatch[k].configure(background=value)
        if name=="Custom" and not all(valid(v) for v in colors.values()):
            self.theme_note.set("Invalid HEX colour. Use #RRGGBB.");return False
        if name!="Custom":
            colors={k:v if valid(v) else self.settings["custom_colors"][k] for k,v in colors.items()}
        self.appearance.update(theme=name,custom_colors=colors)
        self.apply_theme();self.update_preference_state();self.theme_note.set(name+" preview — not saved.");return True
    def cancel_theme(self):
        for k,v in self.custom_vars.items():v.set(self.settings["custom_colors"][k])
        self.theme_choice.set(self.settings["theme"]);self.preview_theme();self.theme_note.set("Saved theme restored.")
    def reset_theme(self):
        for k,v in self.custom_vars.items():v.set(DEFAULTS["custom_colors"][k])
        self.select_theme("Dark")
    def apply_theme(self):
        pal=palette_for(self.appearance);dark(self.root,palette=pal);self.preview_typography()
        self.settings_canvas.configure(background=pal["bg"]);self.detail_canvas.configure(background=pal["bg"])
        style=ttk.Style(self.root)
        for name,(button,swatch) in self.theme_tiles.items():
            bg,panel,accent=BASE[name];key="Theme"+name+".TButton"
            style.configure(key,background=accent,foreground=contrast(accent),bordercolor=panel,font="TVCBodyBold")
            style.map(key,background=[("active",mix(accent,contrast(accent),.12))],foreground=[("active",contrast(mix(accent,contrast(accent),.12)))])
            selected=self.appearance["theme"]==name
            button.configure(text=("✓ " if selected else "")+name)
            swatch.configure(highlightbackground=accent if selected else panel,highlightthickness=2 if selected else 1)
        for widget in (self.desc,self.credits):widget.configure(background=pal["panel"],foreground=pal["panel_text"],insertbackground=pal["panel_text"])
        self.configure_download_tags();self.refresh_downloads()
        if self.detail:render_description(self.desc,self.detail.get("_sText") or self.detail.get("_sDescription") or "No description provided.",pal)
        self.fit_detail()
    def open_diagnostics(self):
        import sys,subprocess
        if getattr(sys,"frozen",False):
            target=Path(sys.executable).with_name("TvC Diagnostics.exe")
            if not target.is_file():raise ValueError("Diagnostics companion not installed. It is an optional developer utility.")
            if os.name=="nt":
                import ctypes
                kernel=ctypes.windll.kernel32;kernel.SetDllDirectoryW(None)
                try:subprocess.Popen([str(target)])
                finally:kernel.SetDllDirectoryW(getattr(sys,"_MEIPASS",None))
            else:subprocess.Popen([str(target)])
        else:
            subprocess.Popen([str(Path(sys.executable).with_name("pythonw.exe")),str(Path(__file__).with_name("diagnostics_app.py"))])
    def detect(self):
        found=detect_games([self.m.game]);self.status.set("Detected: "+"; ".join(map(str,found)) if found else "No installations detected")
    def choose_game(self):
        path=filedialog.askdirectory(title="Select the folder containing tvc.exe",parent=self.root)
        if not path:return
        p=Path(path).resolve()
        if not valid_game(p):raise ValueError("Not a valid TvC Stars installation.")
        if p!=self.m.game and self.m.state.get("deployed"):
            raise ValueError("This library has deployment history. Changing installations requires a migration; current installation preserved.")
        self.settings["game_path"]=str(p);self.save_settings(self.settings);self.status.set("Game folder saved. Restart the manager to use it.")
