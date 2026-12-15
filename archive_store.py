"""Persistent download records and conservative manual/README mapping."""
from pathlib import Path
import hashlib,json,re,shutil,tempfile,uuid,zipfile

DOC={".txt",".md",".nfo",".pdf",".url"}
def docs_and_payload(base):
    from manager import tree
    items=list(tree(base).values())
    return [p for _,p,_ in items if p.suffix.lower() in DOC],[p for _,p,_ in items if p.suffix.lower() not in DOC]

def readme_map(base,game):
    """Map only when every payload has a unique explicit README destination, existing on disc."""
    from manager import safe_parts
    docs,files=docs_and_payload(base)
    if not docs or not files:return None
    disc=game/"juego/DATA/files"
    if not disc.is_dir():return None
    paths={}
    for p in docs:
        if p.suffix.lower() not in {".txt",".md",".nfo"} or p.stat().st_size>256*1024:continue
        for line in p.read_text(encoding="utf-8",errors="replace").splitlines():
            line=line.strip().strip('"\x60').replace("\\","/")
            if line.startswith("files/"):line=line[6:]
            if "/" not in line or not re.fullmatch(r"[\w./ -]+",line):continue
            try:parts=safe_parts(line)
            except ValueError:continue
            dst=disc.joinpath(*parts)
            if dst.is_file():
                paths.setdefault(parts[-1].casefold(),set()).add("/".join(parts))
    mapping={}
    for p in files:
        opts=paths.get(p.name.casefold(),set())
        if len(opts)!=1:return None
        rel=next(iter(opts))
        if rel.casefold() in {x.casefold() for x in mapping.values()}:return None
        mapping[p]=rel
    return mapping

def extract(source,base):
    from manager import safe_parts,MAX_FILES,MAX_BYTES
    from compatibility import extract_7z
    if source.suffix.lower() in {".rar",".7z"}:
        extract_7z(source,base,safe_parts,MAX_FILES,MAX_BYTES);return
    if source.suffix.lower()!=".zip":raise ValueError("Unsupported archive")
    with zipfile.ZipFile(source) as z:
        infos=z.infolist()
        if len(infos)>MAX_FILES or sum(i.file_size for i in infos)>MAX_BYTES:raise ValueError("Archive exceeds limits")
        seen=set()
        for i in infos:
            parts=safe_parts(i.filename);key="/".join(parts).casefold()
            if key in seen or ((i.external_attr>>16)&0o170000)==0o120000:raise ValueError("Duplicate or linked archive entry")
            seen.add(key);dest=base.joinpath(*parts)
            if i.is_dir():dest.mkdir(parents=True,exist_ok=True)
            else:
                dest.parent.mkdir(parents=True,exist_ok=True)
                with z.open(i) as src,dest.open("xb") as out:shutil.copyfileobj(src,out)

class Downloads:
    def __init__(self,data):
        self.data=Path(data);self.root=self.data/"downloads";self.root.mkdir(parents=True,exist_ok=True)
        self.index=self.root/"index.json"
        self.rows=json.loads(self.index.read_text(encoding="utf-8")) if self.index.exists() else []
        changed=False
        for row in self.rows:
            if row["status"] in {"Downloading","Importing"}:row["status"]="Interrupted";changed=True
        if changed:self.save()
        self.migrate_storage()
    def save(self):
        from manager import atomic_json
        atomic_json(self.index,self.rows)
    def add(self,file,detail,status='Downloading'):
        from manager import safe_parts
        ident=uuid.uuid4().hex
        name=file["_sFile"]
        if len(safe_parts(name))!=1:raise ValueError("Unsafe filename")
        row={"id":ident,"filename":name,"name":detail["_sName"],"mod_id":detail["_idRow"],"file_id":file["_idRow"],"size":file["_nFilesize"],"md5":file["_sMd5Checksum"],"status":status,"file_date":file.get("_tsDateAdded",0),"version":detail.get("_sVersion") or ""}
        if detail.get("_update_of"):row["update_of"]=detail["_update_of"]
        self.path(row).parent.mkdir()
        self.rows.append(row)
        try:self.save()
        except Exception:
            self.rows.pop();self.path(row).parent.rmdir();raise
        return row
    def archive_parent(self,row):
        from storage_names import package_path,folder_name
        from manager import check_link
        # The package association is persisted before the archive is moved.
        ident=row.get("package_id")
        if ident:
            try:state=json.loads((self.data/"state.json").read_text(encoding="utf-8"))
            except FileNotFoundError:state={}
            pack=next((p for p in state.get("packs",[]) if p["id"]==ident),None)
            if pack:
                folder=package_path(self.data,pack)
                if folder.is_dir():
                    root=folder/"Archives";check_link(root)
                    target=root/folder_name(row);check_link(target)
                    return target
        return None
    def path(self,row):
        from manager import safe_parts
        if not re.fullmatch("[a-f0-9]{32}",row["id"]) or len(safe_parts(row["filename"]))!=1:raise ValueError("Unsafe download record")
        from storage_names import choose
        incoming=choose(self.root,row)
        target=self.archive_parent(row)
        if target is not None:
            if target.exists() and incoming.exists():raise ValueError("Archive exists in two storage locations; no merge performed")
            if not incoming.exists():return target/row["filename"]
        return incoming/row["filename"]
    def migrate_storage(self):
        from storage_names import migrate,folder_name
        from manager import check_link
        names=[folder_name(r).casefold() for r in self.rows]
        if len(names)!=len(set(names)):raise ValueError("Download folder name collision; no migration performed")
        for row in self.rows:
            self.path(row) # Validate record and refuse ambiguous duplicates.
            source=migrate(self.root,row)
            target=self.archive_parent(row)
            if target is not None and source.exists():
                check_link(target.parent)
                target.parent.mkdir(exist_ok=True)
                if target.exists():raise ValueError("Archive target already exists")
                source.rename(target)

    def verified(self,row):
        p=self.path(row)
        if not p.is_file() or p.stat().st_size!=row["size"]:raise ValueError("Archive missing or incomplete; download again")
        with p.open("rb") as f:h=hashlib.file_digest(f,lambda:hashlib.md5(usedforsecurity=False)).hexdigest()
        if h.lower()!=row["md5"].lower():raise ValueError("Archive checksum mismatch")
        return p
    def missing(self,row):
        # An archive that has never finished downloading is not a missing file.
        status=row["status"]
        expected=bool(row.get("package_id")) or status.startswith(("Imported","Updated","Update retained","Needs mapping","Downloaded"))
        return expected and status not in {"Queued","Downloading","Importing"} and not self.path(row).is_file()
    def restore(self,row,source):
        """Copy a verified archive into its canonical cache without modifying the source."""
        from manager import check_link
        source=Path(source)
        dest=self.path(row)
        if dest.exists():raise ValueError("Archive already exists at its expected location")
        check_link(self.root);check_link(source)
        if not source.is_file() or source.stat().st_size!=row["size"]:raise ValueError("Selected file does not match the expected archive size")
        dest.parent.mkdir(parents=True,exist_ok=True);check_link(dest.parent)
        with tempfile.TemporaryDirectory(prefix=".restore-",dir=dest.parent) as folder:
            temp=Path(folder)/"archive"
            shutil.copyfile(source,temp)
            with temp.open("rb") as f:h=hashlib.file_digest(f,lambda:hashlib.md5(usedforsecurity=False)).hexdigest()
            if temp.stat().st_size!=row["size"] or h.lower()!=row["md5"].lower():raise ValueError("Selected file does not match the expected archive checksum")
            # Exclusive publication; no overwrite if the archive reappears.
            import os
            os.link(temp,dest)
        return dest
    def inspect(self,row):
        from manager import tree
        p=self.verified(row)
        with tempfile.TemporaryDirectory() as t:
            base=Path(t);extract(p,base)
            docs,files=docs_and_payload(base)
            lines=[rel for rel,_,_ in tree(base).values()]
            for doc in docs:
                if doc.suffix.lower() in {".txt",".md",".nfo"} and doc.stat().st_size<=256*1024:
                    lines.extend(["","--- "+doc.relative_to(base).as_posix()+" ---",doc.read_text(encoding="utf-8",errors="replace")[:12000]])
            return "\n".join(lines)[:60000]
    def import_row(self,row,manager,prefix=None):
        p=self.verified(row)
        if any(x.get("source",{}).get("file_id")==row["file_id"] and (not x.get("source",{}).get("md5") or x["source"]["md5"].lower()==row["md5"].lower()) for x in manager.state["packs"]):raise ValueError("This GameBanana archive has already been imported")
        if prefix is None:
            pack=manager.import_pack(p,name=row["name"])
        else:
            from manager import safe_parts
            disc=manager.game/"juego/DATA/files"
            parts=safe_parts(prefix)
            dest=disc.joinpath(*parts)
            if not dest.is_dir():raise ValueError("Destination must be an existing disc directory, e.g. fpack/chr/rol")
            with tempfile.TemporaryDirectory() as t:
                base=Path(t)/"unpacked";base.mkdir();extract(p,base)
                docs,payload=docs_and_payload(base)
                if not payload:raise ValueError("No asset payload")
                out=Path(t)/"mapped";out.mkdir()
                for f in payload:
                    if not (dest/f.name).is_file():raise ValueError("No original asset matches "+f.name+" at selected destination")
                    target=out.joinpath(*parts,f.name)
                    if target.exists():raise ValueError("Duplicate filename")
                    target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(f,target)
                pack=manager.import_pack(out,kind="mods",name=row["name"])
        pack["source"]={"provider":"GameBanana","mod_id":row["mod_id"],"file_id":row["file_id"],"file_date":row.get("file_date",0),"md5":row["md5"],"version":row.get("version",""),"url":f"https://gamebanana.com/mods/{row['mod_id']}"}
        manager.save()
        row["status"]="Imported (disabled)";row["package_id"]=pack["id"];self.save()
        # Moving is optional for correctness: path() still resolves staging if interrupted.
        try:self.migrate_storage()
        except OSError:pass
        return pack
