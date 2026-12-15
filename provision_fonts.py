"""Fetch selected open-font families from Google Fonts into local application storage.
No system-wide installation or redistribution; keep each original licence beside its fonts.
"""
from pathlib import Path
import os, urllib.request, urllib.parse, json, io
from concurrent.futures import ThreadPoolExecutor
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
FAMILIES={
"Unbounded":("unbounded",["Unbounded[wght].ttf"]),
"Michroma":("michroma",["Michroma-Regular.ttf"]),
"Chakra Petch":("chakrapetch",["ChakraPetch-Regular.ttf","ChakraPetch-Bold.ttf"]),
"Tomorrow":("tomorrow",["Tomorrow-Regular.ttf","Tomorrow-Bold.ttf"]),
"Space Grotesk":("spacegrotesk",["SpaceGrotesk[wght].ttf"]),
"Sora":("sora",["Sora[wght].ttf"]),
"Exo 2":("exo2",["Exo2[wght].ttf"]),
"Oxanium":("oxanium",["Oxanium[wght].ttf"]),
"Geologica":("geologica",["Geologica[CRSV,SHRP,slnt,wght].ttf"]),
}
def fetch(url,limit=8*1024**2):
    req=urllib.request.Request(url,headers={"User-Agent":"TVCStarsModManager-fonts"})
    with urllib.request.urlopen(req,timeout=30) as r:raw=r.read(limit+1)
    if len(raw)>limit:raise ValueError("Font download exceeds limit")
    return raw
def provision(root):
    root.mkdir(parents=True,exist_ok=True)
    meta=json.loads(fetch("https://api.github.com/repos/google/fonts/commits/main"))
    rev=meta["sha"]
    if len(rev)!=40 or any(c not in "0123456789abcdef" for c in rev):raise ValueError("Invalid revision")
    def one(item):
        family,(slug,names)=item
        dest=root/slug;dest.mkdir(exist_ok=True)
        base=f"https://raw.githubusercontent.com/google/fonts/{rev}/ofl/{slug}/"
        licence=fetch(base+"OFL.txt")
        if b"SIL OPEN FONT LICENSE" not in licence.upper():raise ValueError("OFL not found: "+family)
        (dest/"OFL.txt").write_bytes(licence)
        for name in names:
            raw=fetch(base+urllib.parse.quote(name))
            font=TTFont(io.BytesIO(raw))
            if "fvar" in font:
                # Static local instances provide consistent rendering in Tk/Windows.
                for weight,label in [(400,"Regular"),(700,"Bold")]:
                    axes={a.axisTag:a.defaultValue for a in font["fvar"].axes}
                    axes["wght"]=weight
                    instance=instantiateVariableFont(font,axes,inplace=False,updateFontNames=True)
                    instance.save(dest/(slug+"-"+label+".ttf"))
                    instance.close()
            else:(dest/name).write_bytes(raw)
            font.close()
        print(family+" ready",flush=True)
    with ThreadPoolExecutor(max_workers=4) as pool:list(pool.map(one,FAMILIES.items()))
    (root/"source.json").write_text(json.dumps({"repository":"https://github.com/google/fonts","revision":rev,"families":list(FAMILIES)},indent=2),encoding="utf-8")
if __name__=="__main__":
    from manager import DATA
    provision(DATA/"fonts")
