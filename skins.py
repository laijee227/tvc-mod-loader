"""Portable declarative skins: no executable content, fonts, paths or scripts."""
import json,re
from pathlib import Path
from ui import valid
def validate_skin(raw):
    if not isinstance(raw,dict) or set(raw)!={"schema","name","colors"} or type(raw["schema"]) is not int or raw["schema"]!=1:raise ValueError("Unsupported skin format (schema 1 required)")
    name=raw["name"]
    if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,47}",name):raise ValueError("Skin name must contain 1–48 ordinary characters")
    c=raw["colors"]
    if not isinstance(c,dict) or set(c)!={"bg","panel","accent"} or not all(valid(x) for x in c.values()):raise ValueError("Skin must contain exactly three HEX colours")
    return {"schema":1,"name":name,"colors":{k:v.upper() for k,v in c.items()}}
def read_skin(path):
    with Path(path).open("rb") as f:raw=f.read(16385)
    if len(raw)>16384:raise ValueError("Skin file exceeds 16 KiB")
    return validate_skin(json.loads(raw))
def load_skins(path):
    try:
        with Path(path).open("rb") as f:raw=f.read(524289)
        if len(raw)>524288:return {}
        items=json.loads(raw)
        if not isinstance(items,list):return {}
        result={}
        for item in items[:100]:
            try:
                skin=validate_skin(item);result[skin["name"]]=skin
            except ValueError:continue
        return result
    except (OSError,ValueError):return {}
