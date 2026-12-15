"""Advisory release discovery. Never executes downloaded code."""
import json,re,urllib.request,urllib.error
CHANNELS=("Stable","Beta","Developer")
REPO="laijee227/tvc-mod-loader"
def version_key(tag):
    m=re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta|rc|dev)(?:[.-](\d+))?)?",str(tag),re.I)
    if not m:return None
    major,minor,patch=map(int,m.group(1,2,3));kind=(m.group(4) or "stable").lower()
    return major,minor,patch,{"dev":0,"alpha":1,"beta":2,"rc":3,"stable":4}[kind],int(m.group(5) or 0)
def eligible_releases(rows,channel,current):
    current=version_key(current)
    if current is None:return []
    out=[]
    for r in rows:
        if not isinstance(r,dict) or r.get("draft"):continue
        tag=r.get("tag_name");key=version_key(tag)
        if key is None or key<=current:continue
        rank=key[3]
        if channel=="Stable" and (rank!=4 or r.get("prerelease")):continue
        if channel=="Beta" and rank<2:continue
        out.append((key,str(tag)))
    return [tag for _,tag in sorted(out,reverse=True)]
def check_releases(channel,current):
    req=urllib.request.Request("https://api.github.com/repos/"+REPO+"/releases?per_page=30",headers={"User-Agent":"TVCStarsModManager","Accept":"application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req,timeout=12) as r:raw=r.read(1024**2+1)
    except urllib.error.HTTPError as e:
        if e.code==404:raise ValueError("Release feed is private or unavailable. No public update channel is active yet.") from e
        raise
    if len(raw)>1024**2:raise ValueError("Release response too large")
    rows=json.loads(raw)
    if not isinstance(rows,list):raise ValueError("Unexpected release response")
    return eligible_releases(rows,channel,current)
