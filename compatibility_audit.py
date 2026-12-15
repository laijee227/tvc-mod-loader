"""Static compatibility evidence, not a guarantee of in-game behaviour."""
from pathlib import Path
from datetime import datetime,timezone
from urllib.error import HTTPError
import json
import gamebanana as gb

def remote_status(source):
    try:
        d=gb.api(f"Mod/{gb.mod_id(str(source['mod_id']))}/ProfilePage")
    except HTTPError as e:
        return ("Unavailable" if e.code in (403,404,410) else "Check failed"),None
    if d.get("_bIsObsolete") is True:return "Deprecated",d
    if any(d.get(k) is True for k in ("_bIsTrashed","_bIsWithheld","_bIsPrivate")):return "Unavailable",d
    if d.get("_aGame",{}).get("_idRow")!=gb.GAME_ID:return "Unverified",None
    current=next((f for f in d.get("_aFiles",[]) if f.get("_idRow")==source.get("file_id")),None)
    if current and current.get("_bIsArchived") is True:return "Archive retired",d
    if current is None:return "File unlisted",d
    if not gb.eligible(current):return "File not eligible",d
    return "Listed",d

def fingerprint(manager):
    from manager import digest,check_link
    p=manager.game/"tvc.exe"
    if not p.is_file():return None
    check_link(p);return digest(p)

def asset_snapshot(manager,pack):
    from manager import tree,digest,safe_parts,check_link
    disc=manager.game/"juego/DATA/files"
    result={}
    for _,(rel,_,_) in tree(manager.package_path(pack["id"])/"mods").items():
        parts=safe_parts(rel);p=disc
        for part in parts:
            p=p/part;check_link(p)
        result[rel]=digest(p) if p.is_file() else None
    return result

def scan(manager,record=True):
    """Persist first observation independently of profile state; never silently rebase."""
    from manager import atomic_json
    path=manager.data/"compatibility.json"
    baseline=json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if baseline.get("game")!=str(manager.game):
        baseline={"game":str(manager.game),"packages":{}}
    entries=baseline["packages"];exe=fingerprint(manager);reports={};changed=False
    for pack in manager.state["packs"]:
        ident=pack["id"];now=asset_snapshot(manager,pack)
        old=entries.get(ident)
        if old is None:
            old={"exe":exe,"assets":now,"observed":datetime.now(timezone.utc).isoformat()}
            entries[ident]=old;changed=True
        issues=[]
        if exe!=old["exe"]:issues.append(("Review","Game executable changed since first observation"))
        for rel,current in now.items():
            if rel not in old["assets"]:issues.append(("Review","New package path: "+rel));continue
            previous=old["assets"][rel]
            if previous is not None and current is None:issues.append(("Missing","Original asset removed: "+rel))
            elif previous is not None and current!=previous:issues.append(("Review","Original asset changed: "+rel))
            elif previous is None and current is None:issues.append(("Unverified","No matching original asset: "+rel))
            elif previous is None:issues.append(("Review","Original asset now exists: "+rel))
        if "textures" in pack.get("types",[]) and exe!=old["exe"]:
            issues.append(("Review","Texture hashes require in-game validation after game update"))
        reports[ident]={"name":pack["name"],"issues":issues,"first_observed":old["observed"]}
    if record and changed:atomic_json(path,baseline)
    return reports

def overlap(manager,old_id,new_id):
    """Compare update's destination set with enabled peers in every affected profile."""
    from manager import tree
    def keys(ident):
        return {(k,p.name.casefold() if k=="textures" else key):rel
                for k in manager.targets for key,(rel,p,h) in tree(manager.package_path(ident)/k).items()}
    byid={p["id"]:p for p in manager.state["packs"]}
    old,new=keys(old_id),keys(new_id);issues=[]
    for name,profile in manager.state["profiles"].items():
        if old_id not in profile["enabled"]:continue
        for peer in profile["enabled"]:
            if peer in (old_id,new_id) or peer not in byid:continue
            shared=set(new)&set(keys(peer))
            for k in sorted(shared):
                if k not in old:issues.append(f"{name}: {byid[new_id]['name']} vs {byid[peer]['name']} — {k[0]}/{new[k]}")
    return issues
