"""Discovery and bounded archive extraction for TvC Mod Loader."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading

def valid_game(p):
    return (p/"tvc.exe").is_file() and (p/"juego/DATA/sys").is_dir()

def detect_games(extra=()):
    steam=[]
    if os.name=="nt":
        import winreg
        for hive,key,val in [(winreg.HKEY_CURRENT_USER,r"Software\Valve\Steam","SteamPath"),(winreg.HKEY_LOCAL_MACHINE,r"SOFTWARE\WOW6432Node\Valve\Steam","InstallPath")]:
            try:
                with winreg.OpenKey(hive,key) as k:
                    steam.append(Path(winreg.QueryValueEx(k,val)[0]))
            except OSError:
                pass
    steam.append(Path(os.environ.get("ProgramFiles(x86)","C:/Program Files (x86)"))/"Steam")
    roots=list(steam)
    for s in steam:
        f=s/"steamapps/libraryfolders.vdf"
        if f.is_file():
            roots.extend(Path(p.replace("\\\\","\\")) for p in re.findall(r'"path"\s+"([^"]+)"',f.read_text(encoding="utf-8",errors="replace")))
    candidates=list(map(Path,extra))
    for s in roots:
        common=s/"steamapps/common"
        if common.is_dir():
            for p in common.iterdir():
                if "tvc" in p.name.casefold() or "tatsunoko" in p.name.casefold():
                    candidates.extend([p,p/"TvC_Stars",p/"TvC Stars"])
    found=[]
    for p in candidates:
        p=p.resolve()
        if valid_game(p) and p not in found:
            found.append(p)
    return found

def sevenzip():
    for env in ("ProgramFiles","ProgramFiles(x86)"):
        p=Path(os.environ.get(env,"C:/Program Files"))/"7-Zip/7z.exe"
        if p.is_file():
            return str(p)
    return shutil.which("7z") or shutil.which("7zz")

def extract_7z(source, base, safe_parts, max_files, max_bytes):
    """Never let external extractor choose output paths: stream validated members."""
    exe=sevenzip()
    if not exe:
        raise ValueError("RAR/7z import requires installed 7-Zip")
    flags=0x08000000 if os.name=="nt" else 0
    source=str(source.resolve())
    r=subprocess.run([exe,"l","-slt","-ba","-sccUTF-8","-pTVCMM_NO_PASSWORD","--",source],capture_output=True,timeout=60,creationflags=flags)
    if r.returncode or len(r.stdout)>32*1024*1024:
        raise ValueError("Archive listing failed or exceeds limit (encrypted archives not supported)")
    listing=r.stdout.decode("utf-8",errors="strict").replace("\r\n","\n")
    records=[]
    seen=set()
    total=0
    for block in re.split(r"\n\s*\n",listing.strip("\n")):
        if not block.strip():
            continue
        fields={}
        for line in block.splitlines():
            if " = " not in line:
                raise ValueError("Malformed archive metadata")
            k,v=line.split(" = ",1)
            if k in fields:
                raise ValueError("Ambiguous archive metadata")
            fields[k]=v
        if "Path" not in fields or "Size" not in fields:
            raise ValueError("Missing archive metadata")
        name=fields["Path"]
        parts=safe_parts(name)
        key="/".join(parts).casefold()
        if key in seen or any("link" in k.casefold() and v.strip() not in {"", "-"} for k,v in fields.items()) or fields.get("Alternate Stream")=="+" or fields.get("Split Before")=="+" or fields.get("Split After")=="+" or fields.get("Encrypted")=="+":
            raise ValueError("Duplicate, linked or encrypted archive member: "+name)
        attrs=fields.get("Attributes","")
        if re.search(r"(?:^|\s)l[rwx-]{9}",attrs):
            raise ValueError("Symbolic link refused")
        seen.add(key)
        isdir=fields.get("Folder")=="+" or attrs.startswith("D")
        size=int(fields["Size"] or "0")
        if size<0:
            raise ValueError("Invalid member size")
        total+=size
        if len(seen)>max_files or total>max_bytes:
            raise ValueError("Archive exceeds limits")
        records.append((name,parts,isdir,size))
    for name,parts,isdir,size in records:
        target=base.joinpath(*parts)
        if isdir:
            target.mkdir(parents=True,exist_ok=True)
            continue
        target.parent.mkdir(parents=True,exist_ok=True)
        # Member selection is literal; listfile syntax and option-like names refused.
        if name.startswith(("@","-")):
            raise ValueError("Unsupported archive member name")
        cmd=[exe,"x","-so","-spd","-r-","-y","-pTVCMM_NO_PASSWORD","--",source,name]
        with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=flags) as p:
            n=0
            watchdog=threading.Timer(120,lambda: p.kill() if p.poll() is None else None)
            watchdog.daemon=True
            watchdog.start()
            try:
                with target.open("xb") as f:
                    while True:
                        chunk=p.stdout.read(1024*1024)
                        if not chunk:
                            break
                        n+=len(chunk)
                        if n>size:
                            raise ValueError("Extracted member exceeds declared size")
                        f.write(chunk)
                if p.wait(timeout=60)!=0 or n!=size:
                    raise ValueError("Archive member extraction failed: "+name)
            finally:
                watchdog.cancel()
                if p.poll() is None:
                    p.kill()
                    p.wait()

def recognize(base, game, tree, structured=False):
    """Find unambiguous wrapper, explicit roots, texture-only pack or known disc tree."""
    base=Path(base)
    wrappers=[base]
    p=base
    for _ in range(6):
        dirs=[x for x in p.iterdir() if x.is_dir() and x.name.casefold() not in {"__macosx"}]
        files=[x for x in p.iterdir() if x.is_file() and x.suffix.lower() not in {".txt",".md",".nfo",".url",".pdf"}]
        if len(dirs)!=1 or files:
            break
        p=dirs[0]
        if p.name.casefold() in {"mods","textures","fpack","snd","thp"}:
            break
        wrappers.append(p)
    for p in wrappers:
        roots={x.name.casefold():x for x in p.iterdir() if x.is_dir() and x.name.casefold() in {"mods","textures"}}
        if roots:
            return roots
    if not structured:
        entries=tree(base)
        if any(p.name.lower().startswith("tex1_") and p.suffix.lower()==".png" for _,p,_ in entries.values()):
            if all(p.suffix.lower() in {".png",".txt",".md",".nfo",".url",".pdf",".jpg",".jpeg"} for _,p,_ in entries.values()):
                return {"textures":base}
        disc=game/"juego/DATA/files"
        known={x.name.casefold() for x in disc.iterdir()} if disc.is_dir() else {"fpack","snd","thp","opening.bnr"}
        for p in wrappers:
            names={x.name.casefold() for x in p.iterdir() if x.suffix.lower() not in {".txt",".md",".nfo",".url",".pdf"}}
            if names and names<=known:
                return {"mods":p}
    raise ValueError("Cannot confidently identify mod layout. Select explicit mods or textures import.")
