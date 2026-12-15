"""Readable storage names with stable IDs and resumable legacy migration."""
from pathlib import Path
import re

def folder_name(row):
    ident=row["id"]
    if not isinstance(ident,str) or not re.fullmatch("[a-f0-9]{32}",ident):raise ValueError("Invalid storage ID")
    name=re.sub(r'[<>:"/\\|?*\x00-\x1f]'," - ",str(row.get("name") or "Mod"))
    name=re.sub(r"\s+"," ",name).strip(" .")[:70].rstrip(" .") or "Mod"
    from manager import RESERVED
    if name.split(".")[0].upper() in RESERVED:name="Mod - "+name
    # A fixed suffix avoids collisions and makes names recoverable without rewriting records.
    return name+" ["+ident[:12]+"]"

def paths(root,row):
    root=Path(root)
    return root/row["id"],root/folder_name(row)

def choose(root,row):
    from manager import check_link
    old,new=paths(root,row)
    check_link(root);check_link(old);check_link(new)
    if old.exists() and new.exists():raise ValueError("Conflicting legacy and named folders; no merge performed")
    return old if old.exists() else new

def migrate(root,row):
    old,new=paths(root,row)
    current=choose(root,row)
    if current==old:
        if not old.is_dir():raise ValueError("Legacy storage is not a directory")
        old.rename(new)
    return new

def package_path(data,pack):
    return choose(Path(data)/"mod library",pack)
