"""Explicitly map standalone local files without altering disc data."""
import tempfile,shutil
from pathlib import Path
def import_loose(manager,paths,prefix=None):
    from manager import safe_parts,check_link
    paths=list(map(Path,paths))
    if not paths:raise ValueError("No files selected")
    with tempfile.TemporaryDirectory() as t:
        root=Path(t)
        if prefix is None:
            if not all(p.name.lower().startswith("tex1_") and p.suffix.lower()==".png" for p in paths):raise ValueError("Only Dolphin tex1 PNGs can be imported without a destination")
            dest=root;kind="textures"
        else:
            parts=safe_parts(prefix);disc=manager.game/"juego/DATA/files";original=disc.joinpath(*parts)
            if not original.is_dir():raise ValueError("Destination directory does not exist")
            dest=root.joinpath(*parts);dest.mkdir(parents=True);kind="mods"
        seen=set()
        for p in paths:
            check_link(p);safe_parts(p.name)
            if not p.is_file() or p.name.casefold() in seen:raise ValueError("Invalid or duplicate source file")
            seen.add(p.name.casefold())
            if prefix is not None and not (original/p.name).is_file():raise ValueError("No matching original asset: "+p.name)
            shutil.copy2(p,dest/p.name)
        return manager.import_pack(root,kind=kind,name=paths[0].stem if len(paths)==1 else paths[0].parent.name+" files")
