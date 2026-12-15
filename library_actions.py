"""Reviewable updates and deterministic priority reordering."""
from copy import deepcopy
from advanced import capture
import gamebanana as gb

def reorder(state, ids, target, after=False):
    ids=set(ids)
    packs=state["packs"]
    moving=[p for p in packs if p["id"] in ids]
    if not moving or target in ids:return False
    rest=[p for p in packs if p["id"] not in ids]
    i=next((i for i,p in enumerate(rest) if p["id"]==target),None)
    if i is None:return False
    i+=bool(after)
    new=rest[:i]+moving+rest[i:]
    if new==packs:return False
    state["packs"]=new
    return True

def candidates(pack,detail):
    src=pack.get("source",{})
    if detail.get("_idRow")!=src.get("mod_id"):return []
    files=[f for f in detail.get("_aFiles",[]) if gb.eligible(f)]
    current=next((f for f in files if f["_idRow"]==src.get("file_id")),None)
    date=src.get("file_date") or (current.get("_tsDateAdded",0) if current else 0)
    return [f for f in files if
        (f["_idRow"]==src.get("file_id") and src.get("md5") and f["_sMd5Checksum"].lower()!=src["md5"].lower())
        or (f["_idRow"]!=src.get("file_id") and date and f.get("_tsDateAdded",0)>date
            and f["_sMd5Checksum"].lower()!=str(src.get("md5","")).lower())]

def activate_update(manager,old_id,new_id):
    """Keep old package available as disabled backup; replace profile references only."""
    state=manager.state
    before=deepcopy(state)
    try:
        capture(state)
        old=next(p for p in state["packs"] if p["id"]==old_id)
        new=next(p for p in state["packs"] if p["id"]==new_id)
        if old is new or old.get("superseded_by"):raise ValueError("Previous package has already been superseded")
        if old.get("source",{}).get("mod_id")!=new.get("source",{}).get("mod_id"):raise ValueError("Update belongs to a different mod")
        active=old["enabled"]
        old["enabled"]=False;old["superseded_by"]=new_id
        new["enabled"]=active;new["previous_package"]=old_id
        def replace(seq):
            out=[]
            for ident in seq:
                if ident==old_id:ident=new_id
                if ident not in out:out.append(ident)
            return out
        for profile in state["profiles"].values():
            profile["enabled"]=replace(profile["enabled"])
            profile["order"]=replace(profile["order"])
            if old_id not in profile["order"]:profile["order"].append(old_id)
        packs=state["packs"];packs.remove(new);idx=packs.index(old);packs.insert(idx,new)
        manager.save()
    except Exception:
        manager.state=before
        raise
