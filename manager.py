"""TvC Mod Loader — independent prototype."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
import zipfile

from compatibility import detect_games, valid_game, extract_7z, recognize
from recovery import recover

from advanced import init_profiles, capture, policy, conflicts, enqueue

VERSION = "0.4.0-alpha.8"
DEFAULT_GAME = Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Steam/steamapps/common/TvC Stars/TvC_Stars"
def application_root(executable=None, source=None, frozen=None):
    """Resolve portable storage independently of the working directory."""
    if frozen is None:frozen=getattr(sys,"frozen",False)
    if frozen:return Path(executable or sys.executable).resolve().parent
    root=Path(source or __file__).resolve().parent
    if root.name.casefold()=="source":
        if root.parent.name.casefold()=="development":
            return root.parent.parent/"builds"/"TvC Mod Loader"
        if root.parent.name.casefold()=="tvc mod loader development":
            return root.parent.parent/"TvC Mod Loader"
        return root.parent
    return root

DATA = application_root() / "data"
MANAGED_TEXTURES = "TVC Mod Manager"
MAX_BYTES = 2 * 1024**3
MAX_FILES = 20000
BAD = re.compile(r'[<>:"|?*\x00-\x1f]')
RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1,10)), *(f"LPT{i}" for i in range(1,10))}
def safe_parts(name):
    name = name.replace("\\", "/")
    p = PurePosixPath(name)
    parts = name.rstrip("/").split("/")
    if not parts or p.is_absolute() or any(not x or x in (".","..") or BAD.search(x) or x.endswith((" ",".")) or x.split(".")[0].upper() in RESERVED for x in parts):
        raise ValueError("Unsafe path: " + name)
    return parts

def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with tmp.open("w",encoding="utf-8") as f:
        json.dump(value,f,indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)

def check_link(p):
    if p.is_symlink() or getattr(p, "is_junction", lambda: False)():
        raise ValueError("Linked path refused: " + str(p))

def tree(root):
    if not root.exists():
        return {}
    check_link(root)
    out = {}
    for p in root.rglob("*"):
        check_link(p)
        if p.is_file():
            rel = p.relative_to(root).as_posix()
            safe_parts(rel)
            if rel.casefold() in out:
                raise ValueError("Duplicate path: " + rel)
            out[rel.casefold()] = (rel, p, digest(p))
    return out

def game_running():
    if os.name != "nt":
        return False
    result = subprocess.run(["tasklist", "/FO", "CSV", "/NH", "/FI", "IMAGENAME eq tvc.exe"], capture_output=True, text=True, check=True, creationflags=0x08000000)
    return '"tvc.exe"' in result.stdout.lower()

class Manager:
    def __init__(self, game, data=DATA, running=game_running):
        self.game = Path(game).resolve()
        self.data = Path(data)
        self.running = running
        self.packages = self.data / "mod library"
        self.packages.mkdir(parents=True, exist_ok=True)
        self.state_file = self.data / "state.json"
        self.state = json.loads(self.state_file.read_text(encoding="utf-8")) if self.state_file.exists() else {"packs": [], "deployed": {}}
        self.targets = {"mods": self.game / "mods", "textures": self.game / "textures" / MANAGED_TEXTURES}
        init_profiles(self.state)

    def save(self):
        capture(self.state)
        atomic_json(self.state_file, self.state)

    def package_path(self,ident):
        from storage_names import package_path
        pack=next((p for p in self.state["packs"] if p["id"]==ident),None)
        if pack is None:raise ValueError("Unknown package")
        return package_path(self.data,pack)

    def migrate_storage(self):
        from storage_names import migrate,folder_name
        names=[folder_name(p).casefold() for p in self.state["packs"]]
        if len(names)!=len(set(names)):raise ValueError("Package folder name collision; no migration performed")
        for pack in self.state["packs"]:migrate(self.packages,pack)

    def import_pack(self, source, kind="auto", name=None, destination=None):
        source = Path(source)
        ident = uuid.uuid4().hex
        from storage_names import folder_name
        folder = self.packages / folder_name({"id":ident,"name":name or source.stem})
        folder.mkdir()
        try:
            with tempfile.TemporaryDirectory() as temp:
                base = Path(temp)
                if source.is_file() and source.suffix.lower() == ".zip":
                    with zipfile.ZipFile(source) as z:
                        infos = z.infolist()
                        if len(infos) > MAX_FILES or sum(i.file_size for i in infos) > MAX_BYTES:
                            raise ValueError("ZIP exceeds import limits")
                        seen = set()
                        for i in infos:
                            parts = safe_parts(i.filename)
                            key = "/".join(parts).casefold()
                            if key in seen or (i.external_attr >> 16) & 0o170000 == 0o120000:
                                raise ValueError("Duplicate or linked ZIP entry: " + i.filename)
                            seen.add(key)
                            target = base.joinpath(*parts)
                            if i.is_dir():
                                target.mkdir(parents=True, exist_ok=True)
                            else:
                                target.parent.mkdir(parents=True, exist_ok=True)
                                with z.open(i) as src, target.open("xb") as dst:
                                    shutil.copyfileobj(src, dst)
                elif source.is_file() and source.suffix.lower() in {".rar",".7z"}:
                    extract_7z(source,base,safe_parts,MAX_FILES,MAX_BYTES)
                elif source.is_dir():
                    check_link(source)
                    base = source
                else:
                    raise ValueError("Select a folder or ZIP archive")
                if kind in {"auto","structured"}:
                    try:
                        roots=recognize(base,self.game,tree,structured=kind=="structured")
                    except ValueError:
                        if kind!="auto":raise
                        from archive_store import readme_map
                        mapping=readme_map(base,self.game)
                        if not mapping:raise
                        mapped=Path(tempfile.mkdtemp(prefix="readme-map-",dir=temp))
                        for src,rel in mapping.items():
                            dst=mapped.joinpath(*safe_parts(rel))
                            dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dst)
                        roots={"mods":mapped}
                elif kind in self.targets:
                    roots = {kind: base}
                elif kind == "mapped":
                    parts=safe_parts(destination or "")
                    disc=self.game/"juego/DATA/files"
                    if not disc.joinpath(*parts).is_dir():
                        raise ValueError("Choose an existing disc asset directory")
                    # Strip one unambiguous wrapper; never guess a character.
                    dirs=[x for x in base.iterdir() if x.is_dir()]
                    if len(dirs)==1 and not any(x.is_file() for x in base.iterdir()):base=dirs[0]
                    roots={"mods":base}
                else:
                    raise ValueError("Invalid package type")
                count = total = 0
                hashes = set()
                for k, root in roots.items():
                    for _, (rel, p, h) in tree(root).items():
                        if k == "textures":
                            if not p.name.lower().startswith("tex1_") or p.suffix.lower() != ".png":
                                continue
                            key = p.name.casefold()
                            if key in hashes:
                                raise ValueError("Duplicate texture name: " + p.name)
                            hashes.add(key)
                        elif p.suffix.lower() in {".exe",".dll",".bat",".cmd",".ps1",".vbs",".js",".msi",".lnk",".scr",".com",".py",".reg"}:
                            raise ValueError("Executable or script refused: " + rel)
                        if kind == "mapped" and p.suffix.lower() in {".txt",".md",".nfo",".url",".pdf"}:continue
                        count += 1
                        total += p.stat().st_size
                        if count > MAX_FILES or total > MAX_BYTES:
                            raise ValueError("Package exceeds import limits")
                        if kind == "mapped":
                            if p.suffix.lower() in {".txt",".md",".nfo",".url",".pdf"}:continue
                            rel="/".join(parts)+"/"+rel
                            if not (disc/rel).is_file():raise ValueError("Mapped file does not match original disc path: "+rel)
                        dest = folder/k/rel
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(p, dest)
                if not count:
                    raise ValueError("No supported files found")
            pack = {"id": ident, "name": name or source.stem, "enabled": False, "files": count, "types": sorted(roots)}
            self.state["packs"].append(pack)
            try:
                self.save()
            except Exception:
                self.state["packs"].pop()
                raise
            return pack
        except Exception:
            shutil.rmtree(folder, ignore_errors=True)
            raise

    def plan(self):
        plan = {k: {} for k in self.targets}
        owners = {}
        existing = {}
        texture_root = self.game/"textures"
        if texture_root.exists():
            check_link(texture_root)
            for p in texture_root.rglob("*.png"):
                check_link(p)
                if not p.is_relative_to(self.targets["textures"]):
                    existing[p.name.casefold()] = p
        for pack in self.state["packs"]:
            if not pack["enabled"]:
                continue
            for k in plan:
                for key, item in tree(self.package_path(pack["id"])/k).items():
                    rel,p,h = item
                    collision = (k, p.name.casefold() if k == "textures" else key)
                    if collision in owners:
                        if policy(self.state)!="priority":
                            raise ValueError(f"Conflict: {rel} in {pack['name']} and {owners[collision]}")
                        for oldkey,(_,oldpath,_) in list(plan[k].items()):
                            if (oldpath.name.casefold() if k=="textures" else oldkey)==collision:
                                del plan[k][oldkey]
                    if k == "textures" and p.name.casefold() in existing:
                        raise ValueError("Conflicts with existing texture: " + p.name)
                    owners[collision] = pack["name"]
                    plan[k][key] = item
        return plan

    def recover_pending(self):
        stages=list(self.game.glob(".tvcmm-*"))
        if stages and self.running():
            raise ValueError("Close the game before recovering interrupted deployment")
        if len(stages)>1:
            raise ValueError("Multiple recovery directories; inspect manually")
        return [recover(self,stage,tree,check_link) for stage in stages]

    def apply(self,progress=None):
        notify=progress or (lambda done,total,label:None)
        notify(0,1,"Checking game and deployment")
        if not (self.game/"tvc.exe").is_file():
            raise ValueError("Game executable not found")
        if self.running():
            raise ValueError("Close TvC Stars before applying mods")
        self.recover_pending()
        prior = self.state["deployed"]
        if prior and prior.get("game") != str(self.game):
            raise ValueError("Previous deployment belongs to another installation")
        for k, target in self.targets.items():
            check_link(target.parent)
            actual = {key: h for key, (_,_,h) in tree(target).items()}
            expected = prior.get(k, {})
            if actual != expected:
                raise ValueError("Unmanaged or changed files in " + str(target) + ". Nothing overwritten.")
        plan = self.plan()
        total=sum(len(v) for v in plan.values())+2;done=0
        notify(0,total,"Staging verified mod files")
        new = {"game": str(self.game), "transaction": uuid.uuid4().hex, **{k: {key:h for key,(_,_,h) in files.items()} for k,files in plan.items()}}
        stage = Path(tempfile.mkdtemp(prefix=".tvcmm-", dir=self.game))
        atomic_json(stage/"journal.json", {"schema":1,"game":str(self.game),"prior":prior,"new":new})
        try:
            for k, files in plan.items():
                for _,(rel,p,h) in files.items():
                    dest = stage/"new"/k/rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(p,dest)
                    if digest(dest) != h:
                        raise IOError("Copy verification failed")
                    done+=1;notify(done,total,"Staging verified mod files")
            if self.running():
                raise ValueError("Game started during staging; close it first")
            for k,target in self.targets.items():
                if target.exists():
                    old = stage/"old"/k
                    old.parent.mkdir(parents=True, exist_ok=True)
                    target.rename(old)

                fresh = stage/"new"/k
                if fresh.exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    fresh.rename(target)

            done+=1;notify(done,total,"Saving deployment manifest")
            self.state["deployed"] = new
            try:
                self.save()
            except Exception:
                self.state["deployed"] = prior
                raise
        except Exception:
            try:
                recover(self,stage,tree,check_link)
            except Exception as recovery:
                raise RuntimeError("Rollback needs attention. Recovery data: " + str(stage)) from recovery
            raise
        recover(self,stage,tree,check_link)
        notify(total,total,"Deployment complete")
        return sum(len(v) for v in plan.values())

    def launch(self):
        if self.running():
            raise ValueError("Game is already running")
        self.recover_pending()
        # A frozen application's DLL search path must not leak into the game.
        if os.name=="nt" and getattr(sys,"frozen",False):
            import ctypes
            kernel=ctypes.windll.kernel32
            kernel.SetDllDirectoryW(None)
            try:subprocess.Popen([str(self.game/"tvc.exe"), r"juego\DATA\sys"], cwd=self.game)
            finally:kernel.SetDllDirectoryW(getattr(sys,"_MEIPASS",None))
        else:
            subprocess.Popen([str(self.game/"tvc.exe"), r"juego\DATA\sys"], cwd=self.game)

def gui(game):
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    from ui import dark
    from workspace import Workspace, settings_read
    from typography import load_local_fonts
    load_local_fonts(DATA/"fonts")
    root = tk.Tk()
    dark(root)
    icon=DATA/"app-icon.ico"
    if icon.is_file():
        try: root.iconbitmap(str(icon))
        except tk.TclError: pass
    root.withdraw()
    settings_path=DATA/"settings.json"
    settings=settings_read(settings_path)
    if game is None and settings["game_path"] and valid_game(Path(settings["game_path"])):
        game=Path(settings["game_path"])
    if game is None:
        found=detect_games([DEFAULT_GAME])
        if len(found)==1:
            game=found[0]
        else:
            picked=filedialog.askdirectory(title="Select TvC_Stars folder containing tvc.exe")
            if not picked:
                root.destroy(); return
            game=Path(picked)
    if not valid_game(Path(game)):
        messagebox.showerror("Game not found","Select the TvC_Stars folder containing tvc.exe and juego/DATA/sys.")
        root.destroy(); return
    # Lock entire interactive session; Windows releases this lock on process exit.
    lock=None
    if os.name=="nt":
        import msvcrt
        DATA.mkdir(parents=True,exist_ok=True)
        lock=(DATA/"manager.lock").open("a+b")
        lock.seek(0); lock.write(b"0"); lock.flush(); lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            messagebox.showerror("Manager already open","Close the other manager instance first.")
            lock.close(); root.destroy(); return
    m = Manager(game)
    m.migrate_storage()
    try:
        recovery_note="; ".join(m.recover_pending())
    except Exception as e:
        recovery_note="Recovery blocked: "+str(e)
    root.deiconify()
    Workspace(root,m,VERSION,settings,lambda value:atomic_json(settings_path,value),recovery_note)
    root.mainloop()
    if lock is not None:
        lock.close()

if __name__ == "__main__":
    from dpi import enable_dpi_awareness
    enable_dpi_awareness()
    parser = argparse.ArgumentParser()
    parser.add_argument("--game", type=Path, default=None)
    parser.add_argument("--uri")
    parser.add_argument("--self-test",type=Path,help="Write isolated runtime diagnostic results to a JSON file")
    args = parser.parse_args()
    if args.self_test:
        from runtime_check import run
        raise SystemExit(run(args.self_test))
    if args.uri:
        enqueue(DATA,args.uri,atomic_json)
        # Existing manager consumes inbox; otherwise start it normally.
        if os.name=="nt":
            import msvcrt
            lock=(DATA/"manager.lock").open("a+b")
            lock.seek(0)
            try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            except OSError:lock.close();raise SystemExit(0)
            lock.close()
    gui(args.game)
