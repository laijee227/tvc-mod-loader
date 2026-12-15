"""Offline smoke test of the packaged application, using disposable data only."""
import tempfile,copy,sys,traceback,io
from pathlib import Path
def run(report):
    from manager import Manager,atomic_json,VERSION
    result={"version":VERSION,"frozen":bool(getattr(sys,"frozen",False)),"checks":{}}
    root=None
    try:
        import tkinter as tk
        from PIL import Image,ImageTk
        from workspace import Workspace,DEFAULTS
        from ui import palette_for
        from advanced import protocol_command
        from metadata import render_description
        with tempfile.TemporaryDirectory(prefix="tvcmm-check-") as folder:
            p=Path(folder);game=p/"game";game.mkdir();(game/"tvc.exe").touch()
            m=Manager(game,p/"library",running=lambda:False)
            sample=p/"sample"/"mods"/"fpack";sample.mkdir(parents=True);(sample/"test.fpk").write_bytes(b"isolated")
            pack=m.import_pack(p/"sample");pack["enabled"]=True
            assert m.apply()==1 and (game/"mods"/"fpack"/"test.fpk").read_bytes()==b"isolated"
            result["checks"]["deployment"]=True
            pack["enabled"]=False;m.apply()
            assert not (game/"mods"/"fpack"/"test.fpk").exists()
            result["checks"]["disable_restore"]=True
            root=tk.Tk()
            from dpi import window_dpi
            result["display"]=window_dpi(root)
            if sys.platform=="win32":
                assert result["display"]["awareness"]>=1,"DPI-unaware rendering"
                assert abs(result["display"]["tk_scaling"]-result["display"]["dpi"]/72)<.15,"Tk scaling does not match Windows DPI"
            result["checks"]["native_dpi"]=True
            settings=copy.deepcopy(DEFAULTS);settings["font_scale"]=130
            w=Workspace(root,m,VERSION,settings,lambda x:atomic_json(p/"settings.json",x));root.geometry("940x600");root.update()
            result["checks"]["tk_window"]=root.winfo_width()>=940
            w.records=[{"_idRow":1,"_sName":"Test mod"}]
            w.show("Discover");root.update()
            render_description(w.desc,"<h2>Sample</h2>"+"<p>Full description text.</p>"*35,palette_for(w.appearance))
            b=io.BytesIO();Image.new("RGB",(640,360),"#4266a0").save(b,format="PNG");w.show_image(b.getvalue());w.fit_detail();root.update()
            assert w.desc.yview()[1]>.99
            assert w.large_image.width()>0
            result["checks"]["image_and_description"]=True
            w.show("Settings");root.update()
            w.set_font_scale(125);w.save_prefs();assert (p/"settings.json").is_file()
            result["checks"]["preferences"]=True
            from layout import FlowRow
            from ui import BASE
            from tkinter import ttk
            def walk(widget):
                for child in widget.winfo_children():
                    yield child
                    yield from walk(child)
            combinations=0
            for scale in (85,110,135):
                w.set_font_scale(scale)
                for page in w.pages:
                    w.show(page);root.update();root.update_idletasks()
                    for flow in walk(w.pages[page]):
                        if isinstance(flow,FlowRow) and flow.winfo_ismapped():
                            for control in flow.items:
                                assert control.winfo_ismapped()
                                assert control.winfo_x()+control.winfo_width()<=flow.winfo_width()+2
                                assert control.winfo_y()+control.winfo_height()<=flow.winfo_height()+2
                    if page=="Library":assert w.library.winfo_height()>40
                    if page=="Discover":assert w.catalog.winfo_height()>40 and w.detail_canvas.winfo_width()>100
                    if page=="Downloads":assert w.downloads.winfo_height()>30
                    if page=="Settings":assert w.pref_save.winfo_ismapped() and w.settings_canvas.winfo_height()>25
                    combinations+=1
            result["page_scale_checks"]=combinations
            result["checks"]["uniform_page_layout"]=True
            for section in w.settings_sections:
                w.show_settings_section(section);root.update()
                assert w.settings_sections[section].winfo_ismapped() and w.pref_save.winfo_ismapped()
            w.show_settings_section("Appearance");root.update()
            if not w.custom_open:w.toggle_custom_colours()
            root.update();assert w.custom_panel.winfo_ismapped()
            result["checks"]["settings_sections"]=True
            w.records=[{"_idRow":1,"_sName":"A very long mod title that must not clip its neighboring columns","_aRootCategory":{"_sName":"Character replacements with a long category"},"_nLikeCount":1234,"_nViewCount":1234567}]
            w.show("Discover");w.render_catalog();root.update()
            assert sum(w.catalog.column(k,"width") for k in ("#0","category","likes","views"))<=w.catalog.winfo_width()
            assert w.catalog.set("1","likes")=="1.2K" and w.catalog.set("1","views")=="1.2M"
            assert w.catalog_items["1"]["views"]==1234567
            result["checks"]["catalog_columns"]=True
            import hashlib
            data=b"verified archive bytes"
            row=w.store.add({"_sFile":"test.zip","_idRow":2,"_nFilesize":len(data),"_sMd5Checksum":hashlib.md5(data,usedforsecurity=False).hexdigest()},{"_sName":"Completed example","_idRow":1},status="Imported (disabled)")
            w.store.path(row).write_bytes(data)
            failed=w.store.add({"_sFile":"failed.zip","_idRow":3,"_nFilesize":100,"_sMd5Checksum":"0"*32},{"_sName":"Failed example","_idRow":2},status="Download failed")
            w.show("Downloads");w.download_filter.set("Active & attention");w.refresh_downloads();root.update()
            assert w.downloads.get_children()==(failed["id"],)
            w.download_filter.set("Completed");w.refresh_downloads();root.update()
            assert w.downloads.get_children()==(row["id"],)
            assert w.downloads.winfo_ismapped()
            result["checks"]["download_history"]=True
            assert w.downloads.item(row["id"],"tags")==("completed",)
            moved=p/"relocated.zip"
            w.store.path(row).rename(moved)
            w.download_filter.set("Active & attention");w.refresh_downloads()
            assert w.downloads.item(row["id"],"tags")==("missing",)
            assert w.missing_font.actual("overstrike")
            assert w.downloads.item(failed["id"],"tags")==("failed",)
            w.settings["missing_archive_prompts"]=False
            w.downloads.selection_set(row["id"]);root.update()
            assert "disabled" not in w.archive_buttons["Locate archive"].state()
            calls=[]
            original_ask=w.dialog.askyesno
            w.dialog.askyesno=lambda *a,**kw:calls.append(a) or False
            w.download_selection();assert not calls
            w.settings["missing_archive_prompts"]=True
            w.download_selection();w.download_selection()
            assert len(calls)==1
            w.dialog.askyesno=original_ask
            wrong=p/"wrong.zip";wrong.write_bytes(b"x"*len(data))
            try:w.store.restore(row,wrong)
            except ValueError:pass
            else:raise AssertionError("Wrong archive accepted")
            assert not w.store.path(row).exists()
            w.store.restore(row,moved)
            assert w.store.verified(row).read_bytes()==data and moved.is_file()
            w.refresh_downloads()
            assert row["id"] not in w.download_missing and not w.downloads.exists(row["id"])
            result["checks"]["missing_archive_recovery"]=True
            result["checks"]["download_status_colours"]=True
            result["checks"]["optional_missing_prompt"]=True
            w.show("Settings");w.show_settings_section("General");root.update()
            check=w.settings_checks[0];before=check.variable.get()
            assert check.cget("style")=="Uniform.TCheckbutton"
            check.invoke();assert check.variable.get()!=before
            assert str(w.checkbox_images[bool(check.variable.get())]) in str(check.cget("image"))
            check.invoke();assert check.variable.get()==before
            result["checks"]["uniform_checkboxes"]=True

            w.show("Settings")
            for name in BASE:
                w.select_theme(name);root.update()
                assert ttk.Style(root).lookup("Primary.TButton","background")==BASE[name][2]
            result["checks"]["theme_consistency"]=True
            from colour_picker import choose_color
            def accept_picker():
                for child in root.winfo_children():
                    if isinstance(child,tk.Toplevel):
                        for widget in walk(child):
                            if isinstance(widget,ttk.Button) and widget.cget("text")=="Use colour":
                                widget.invoke();return
                root.after(80,accept_picker)
            root.after(100,accept_picker)
            assert choose_color(root,palette_for(w.appearance),"#C28C40")=="#C28C40"
            result["checks"]["colour_picker"]=True
            # Exercise save-and-quit with a pending, undeployed selection; intercept only exit and dialog.
            pack["enabled"]=True
            messages=[];exited=[]
            w.dialog.askyesno=lambda title,message,**kw: messages.append(message) or False
            w.exit_manager=lambda:exited.append(True)
            w.save_quit()
            assert messages and "not been applied" in messages[-1] and not exited
            w.dialog.askyesno=lambda *a,**kw:True
            w.save_quit()
            assert exited and (m.data/"saved-profile.json").is_file()
            assert not (game/"mods"/"fpack"/"test.fpk").exists()
            result["checks"]["save_quit_no_deployment"]=True
            from local_diagnostics import events,redacted_report,snapshot
            assert not events(m.data)
            w.settings["local_diagnostics"]=True
            assert w.save_profile()
            assert any(e["operation"]=="profile_save" and e["outcome"]=="ok" for e in events(m.data))
            redacted=redacted_report(snapshot(m.data))
            assert "locations" not in redacted
            assert str(m.data) not in __import__("json").dumps(redacted)
            result["checks"]["local_recording_and_redaction"]=True
            # Existing legacy folder names migrate without changing manifest or IDs.
            named=m.package_path(pack["id"]);legacy=m.packages/pack["id"]
            named.rename(legacy);before=__import__("json").dumps(m.state,sort_keys=True)
            m.migrate_storage()
            assert m.package_path(pack["id"])==named and not legacy.exists()
            row["package_id"]=pack["id"];w.store.save();w.store.migrate_storage()
            assert w.store.verified(row).read_bytes()==data
            assert w.store.path(row).is_relative_to(named/"Archives")
            assert __import__("json").dumps(m.state,sort_keys=True)==before
            result["checks"]["unified_named_storage"]=True
            from manager import application_root,DATA
            assert DATA==application_root()/"data"
            assert m.packages==m.data/"mod library"
            assert w.store.root==m.data/"downloads"
            assert snapshot(m.data)["locations"]["Mod library"]["path"]==str(m.packages)
            result["checks"]["portable_application_paths"]=True



            if result["frozen"]:assert protocol_command().startswith('"'+str(Path(sys.executable))+'" --uri')
            result["checks"]["protocol_command"]=True
            root.destroy();root=None
        result["ok"]=all(result["checks"].values())
    except Exception:
        result["ok"]=False;result["error"]=traceback.format_exc()
    finally:
        if root is not None:
            try:root.destroy()
            except Exception:pass
        atomic_json(report,result)
    return 0 if result["ok"] else 1
