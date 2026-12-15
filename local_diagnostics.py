"""Bounded, optional local event records. No networking or raw error messages."""
import json, os, time, threading
from pathlib import Path
from datetime import datetime, timezone

OPERATIONS={"session","profile_save","deployment","game_launch","catalogue","download","import","archive_restore","archive_inspect","update_check","operation","ui_callback"}
OUTCOMES={"started","ok","failed","closed"}
_LOCK=threading.Lock()
MAX_LOG=256*1024

def event(data,enabled,operation,outcome,elapsed=None):
    if not enabled or operation not in OPERATIONS or outcome not in OUTCOMES:return
    entry={"utc":datetime.now(timezone.utc).isoformat(timespec="seconds"),"operation":operation,"outcome":outcome}
    if elapsed is not None:entry["duration_ms"]=max(0,min(86400000,round(elapsed*1000)))
    try:
        root=Path(data)/"diagnostics";root.mkdir(parents=True,exist_ok=True)
        from manager import check_link
        check_link(root)
        path=root/"events.jsonl";old=root/"events.previous.jsonl"
        with _LOCK:
            check_link(path);check_link(old)
            if path.exists() and path.stat().st_size>=MAX_LOG:os.replace(path,old)
            with path.open("a",encoding="utf-8") as f:f.write(json.dumps(entry,separators=(",",":"))+"\n")
    except (OSError,ValueError):pass # Diagnostics never blocks mod operations.

def category(label):
    label=str(label).lower()
    for prefix,name in (("applying","deployment"),("downloading","download"),("verifying and restoring","archive_restore"),("verifying and importing","import"),("inspecting","archive_inspect"),("checking","update_check"),("loading","catalogue")):
        if label.startswith(prefix):return name
    return "operation"

def read_json(path,default,limit=8*1024*1024):
    try:
        from manager import check_link
        check_link(path)
        with path.open("rb") as f:raw=f.read(limit+1)
        if len(raw)>limit:return default
        value=json.loads(raw)
        return value if isinstance(value,type(default)) else default
    except (OSError,ValueError):return default

def events(data):
    result=[]
    for name in ("events.previous.jsonl","events.jsonl"):
        try:
            p=Path(data)/"diagnostics"/name
            from manager import check_link
            check_link(p.parent);check_link(p)
            with p.open("rb") as f:raw=f.read(MAX_LOG+4096)
            for line in raw.splitlines():
                try:r=json.loads(line)
                except (ValueError,UnicodeError):continue
                if not isinstance(r,dict) or r.get("operation") not in OPERATIONS or r.get("outcome") not in OUTCOMES:continue
                utc=r.get("utc","")
                try:stamp=datetime.fromisoformat(utc).isoformat(timespec="seconds")
                except (TypeError,ValueError):continue
                item={"utc":stamp,"operation":r["operation"],"outcome":r["outcome"]}
                if type(r.get("duration_ms")) is int:item["duration_ms"]=max(0,min(86400000,r["duration_ms"]))
                result.append(item)
        except (OSError,ValueError):pass
    return result[-500:]

def snapshot(data,installation=None):
    from manager import VERSION,DEFAULT_GAME,application_root
    from compatibility import sevenzip,valid_game
    from archive_store import Downloads
    data=Path(data)
    settings=read_json(data/"settings.json",{})
    state=read_json(data/"state.json",{})
    deployed=state.get("deployed",{});deployed=deployed if isinstance(deployed,dict) else {}
    configured=settings.get("game_path") or deployed.get("game")
    game=Path(configured) if isinstance(configured,str) and configured else DEFAULT_GAME
    packs=state.get("packs",[]);packs=[p for p in packs if isinstance(p,dict)] if isinstance(packs,list) else []
    rows=read_json(data/"downloads"/"index.json",[])
    counts={"active":0,"completed":0,"attention":0,"missing":0}
    from layout import download_group
    # Avoid Downloads.__init__, which can write recovery state.
    store=Downloads.__new__(Downloads);store.data=data;store.root=data/"downloads"
    for row in rows:
        try:
            if not isinstance(row,dict):continue
            if store.missing(row):counts["missing"]+=1
            else:counts[download_group(row["status"])]+=1
        except (KeyError,TypeError,ValueError,OSError):counts["attention"]+=1
    installation=Path(installation) if installation else application_root()
    locations={"Application":installation/"TvC Mod Loader.exe","Manager data":data,"Mod library":data/"mod library","Incoming downloads and history":data/"downloads","Local diagnostics":data/"diagnostics","Settings":data/"settings.json","Deployment manifest":data/"state.json","Game installation":game,"Managed mods":game/"mods","Managed textures":game/"textures"/"TVC Mod Manager"}
    status={"version":VERSION,"local_recording":settings.get("local_diagnostics") is True,"game_detected":valid_game(game),"archive_engine":"7-Zip available" if sevenzip() else "ZIP only","installed_packs":len(packs),"enabled_packs":sum(p.get("enabled") is True for p in packs),"manifest_files":sum(len(deployed.get(k,{})) for k in ("mods","textures") if isinstance(deployed.get(k),dict)),"downloads":counts,"channel":settings.get("release_channel") if settings.get("release_channel") in ("Stable","Beta","Developer") else "Stable","locations":{k:{"path":str(v),"exists":v.exists()} for k,v in locations.items()},"events":events(data)}
    return status

def redacted_report(status):
    # Explicit allowlist; no paths, file names, usernames, hardware identifiers or mod names.
    keys=("version","local_recording","game_detected","archive_engine","installed_packs","enabled_packs","manifest_files","downloads","channel","events")
    return {k:status[k] for k in keys}
