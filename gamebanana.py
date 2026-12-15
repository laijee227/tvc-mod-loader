"""Read-only catalogue and verified, user-selected downloads from GameBanana."""
import hashlib
import json
from pathlib import Path
import re
import urllib.request
import urllib.parse

GAME_ID=9832
HUB=f"https://gamebanana.com/games/{GAME_ID}"
AGENT="TVCStarsModManager/0.2.2"
MAX_DOWNLOAD=2*1024**3

def trusted(url):
    p=urllib.parse.urlsplit(url)
    h=p.hostname or ""
    return p.scheme=="https" and (h=="gamebanana.com" or h.endswith(".gamebanana.com")) and not p.username and not p.password and p.port in (None,443)

class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not trusted(newurl):
            raise ValueError("Untrusted download redirect")
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def request(url):
    if not trusted(url):
        raise ValueError("Only HTTPS GameBanana URLs are accepted")
    return urllib.request.build_opener(Redirect()).open(urllib.request.Request(url,headers={"User-Agent":AGENT}),timeout=25)

def api(path):
    with request("https://gamebanana.com/apiv11/"+path) as r:
        raw=r.read(8*1024**2+1)
    if len(raw)>8*1024**2:
        raise ValueError("API response too large")
    return json.loads(raw)

def catalog(page=1):
    q=urllib.parse.urlencode({"_nPage":page,"_nPerpage":25,"_aFilters[Generic_Game]":GAME_ID,"_sSort":"Generic_Newest"})
    d=api("Mod/Index?"+q)
    return [x for x in d["_aRecords"] if x.get("_aGame",{}).get("_idRow")==GAME_ID],d["_aMetadata"]

def mod_id(value):
    v=value.strip()
    if v.isascii() and v.isdecimal() and 0<int(v)<10**10:
        return int(v)
    if trusted(v):
        m=re.fullmatch(r"/mods/([0-9]{1,10})/?",urllib.parse.urlsplit(v).path)
        if m and int(m[1])>0:
            return int(m[1])
    raise ValueError("Enter a GameBanana mod page URL or numeric ID")

def eligible(f):
    name=f.get("_sFile","")
    size=f.get("_nFilesize")
    return (
        isinstance(name,str) and Path(name).suffix.lower() in {".zip",".rar",".7z"}
        and "/" not in name and "\\" not in name and ":" not in name
        and type(size) is int and 0<size<=MAX_DOWNLOAD
        and f.get("_sAnalysisState")=="done" and f.get("_sAnalysisResult")=="ok"
        and f.get("_sAvState")=="done" and f.get("_sAvResult")=="clean"
        and f.get("_bIsArchived") is False
        and bool(re.fullmatch(r"[0-9a-fA-F]{32}",str(f.get("_sMd5Checksum",""))))
        and type(f.get("_idRow")) is int and f["_idRow"]>0
    )

def detail(ident):
    d=api(f"Mod/{mod_id(str(ident))}/ProfilePage")
    if d.get("_aGame",{}).get("_idRow")!=GAME_ID:
        raise ValueError("Not a Tatsunoko vs. Capcom mod")
    if any(d.get(k) for k in ("_bIsTrashed","_bIsWithheld","_bIsPrivate","_bIsObsolete")):
        raise ValueError("Unavailable or obsolete submission")
    return d

def download(file, destination, progress=None):
    if not eligible(file):
        raise ValueError("Archive unsupported, archived, oversized or not verified clean by GameBanana")
    # Derive URL from verified file ID; do not trust arbitrary profile URLs.
    url=f"https://gamebanana.com/dl/{file['_idRow']}"
    path=Path(destination)
    if path.exists():
        raise FileExistsError(str(path))
    n=0
    h=hashlib.md5(usedforsecurity=False)
    try:
        with request(url) as r, path.open("xb") as out:
            while True:
                chunk=r.read(1024*1024)
                if not chunk: break
                n+=len(chunk)
                if n>file["_nFilesize"]:
                    raise ValueError("Download exceeds listed size")
                h.update(chunk); out.write(chunk)
                if progress: progress(n,file["_nFilesize"])
        if n!=file["_nFilesize"] or h.hexdigest().lower()!=file["_sMd5Checksum"].lower():
            raise ValueError("Download size or checksum mismatch")
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return path
