"""Profiles, retained downloads, and strictly parsed one-click requests."""
from pathlib import Path
import re, uuid, json, os, sys
from datetime import datetime, timezone
from urllib.parse import unquote

def init_profiles(state):
    if "profiles" not in state:
        state["active_profile"]="Default"
        state["profiles"]={"Default":{"enabled":[p["id"] for p in state["packs"] if p["enabled"]],"order":[p["id"] for p in state["packs"]],"policy":"block"}}
    state.setdefault("active_profile","Default")

def capture(state):
    init_profiles(state)
    p=state["profiles"][state["active_profile"]]
    p["enabled"]=[x["id"] for x in state["packs"] if x["enabled"]]
    p["order"]=[x["id"] for x in state["packs"]]

def switch(state,name):
    capture(state)
    if name not in state["profiles"]:raise ValueError("Profile not found")
    p=state["profiles"][name]
    byid={x["id"]:x for x in state["packs"]}
    order=[i for i in p["order"] if i in byid]
    order.extend(i for i in byid if i not in order)
    state["packs"]=[byid[i] for i in order]
    for x in state["packs"]:x["enabled"]=x["id"] in p["enabled"]
    state["active_profile"]=name

def create(state,name,copy=True):
    name=name.strip()
    if not name or len(name)>60 or any(ord(c)<32 for c in name) or name.casefold() in {x.casefold() for x in state["profiles"]}:raise ValueError("Choose a unique profile name (1–60 characters)")
    capture(state)
    prev=state["profiles"][state["active_profile"]]
    state["profiles"][name]={"enabled":list(prev["enabled"]) if copy else [],"order":list(prev["order"]),"policy":prev["policy"] if copy else "block"}
    switch(state,name)

def policy(state):
    return state.get("profiles",{}).get(state.get("active_profile"),{}).get("policy","block")

def conflicts(manager,tree):
    owners={}; rows=[]
    for p in manager.state["packs"]:
        if not p["enabled"]:continue
        for k in manager.targets:
            for key,(rel,path,h) in tree(manager.package_path(p["id"])/k).items():
                dest=(k,path.name.casefold() if k=="textures" else key)
                if dest in owners:rows.append((k,rel,owners[dest],p["name"]))
                owners[dest]=p["name"]
    return rows

def parse_uri(uri):
    if not isinstance(uri,str) or len(uri)>2048:raise ValueError("Invalid install link")
    # Support own mod-page links and the conventional GB file-url,Mod,id form.
    uri=unquote(uri)
    m=re.fullmatch(r"tvcstarsmod://mod/([1-9][0-9]{0,9})/?",uri,re.I)
    if m:return int(m[1]),None
    m=re.fullmatch(r"tvcstarsmod:(?://)?https://gamebanana\.com/dl/([1-9][0-9]{0,11}),Mod,([1-9][0-9]{0,9})",uri,re.I)
    if m:return int(m[2]),int(m[1])
    raise ValueError("Invalid TvC Stars install link")

def enqueue(data,uri,atomic_json):
    ident,file=parse_uri(uri)
    inbox=data/"inbox";inbox.mkdir(parents=True,exist_ok=True)
    atomic_json(inbox/(uuid.uuid4().hex+".json"),{"mod_id":ident,"file_id":file})
    return ident

def protocol_command():
    if getattr(sys,"frozen",False):
        return f'"{Path(sys.executable)}" --uri "%1"'
    return f'"{Path(sys.executable).with_name("pythonw.exe")}" "{Path(__file__).with_name("manager.py")}" --uri "%1"'

def register_protocol():
    if os.name!="nt":raise ValueError("Windows only")
    import winreg
    base=r"Software\Classes\tvcstarsmod"
    command=protocol_command()
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,base+r"\shell\open\command") as k:
            old=winreg.QueryValueEx(k,"")[0]
        if old!=command:raise ValueError("Protocol is registered to a different application; not overwritten")
    except FileNotFoundError:pass
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,base) as k:
        winreg.SetValueEx(k,"",0,winreg.REG_SZ,"URL:TvC Mod Loader")
        winreg.SetValueEx(k,"URL Protocol",0,winreg.REG_SZ,"")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,base+r"\shell\open\command") as k:winreg.SetValueEx(k,"",0,winreg.REG_SZ,command)
    return "Local tvcstarsmod:// protocol registered for this user"
