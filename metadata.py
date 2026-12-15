"""Normalised public GameBanana metadata and bounded image previews."""
from datetime import datetime
from html.parser import HTMLParser
import io
from urllib.parse import urlsplit
import gamebanana as gb

class Plain(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.parts=[];self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in ("script","style"):self.skip+=1
        elif tag in ("br","p","div","li","h1","h2","h3") and not self.skip:self.parts.append("\n")
    def handle_endtag(self,tag):
        if tag in ("script","style"):self.skip=max(0,self.skip-1)
        elif tag in ("p","div","li") and not self.skip:self.parts.append("\n")
    def handle_data(self,data):
        if not self.skip:self.parts.append(data)

def plain(s):
    parser=Plain();parser.feed(str(s or "")[:200000])
    return "".join(parser.parts).strip()[:12000]

def date(v):
    try:return datetime.fromtimestamp(v).strftime("%d %b %Y")
    except (TypeError,ValueError,OverflowError,OSError):return "Not listed"

def preview_candidates(d,size=220):
    out=[]
    keys=("_sFile","_sFile530","_sFile220","_sFile100") if size=="original" else (f"_sFile{size}","_sFile220","_sFile100","_sFile")
    for x in d.get("_aPreviewMedia",{}).get("_aImages",[])[:12]:
        urls=[]
        for key in keys:
            name=x.get(key)
            if not isinstance(name,str) or not name or "/" in name or "\\" in name or name in (".",".."):continue
            base=x.get("_sBaseUrl","")
            if not isinstance(base,str):continue
            url=base.rstrip("/")+"/"+name
            p=urlsplit(url)
            if gb.trusted(url) and p.hostname=="images.gamebanana.com" and p.path.startswith("/img/") and not p.query and not p.fragment and url not in urls:urls.append(url)
        if urls:out.append(urls)
    return out

def preview_urls(d,size=220):
    return [urls[0] for urls in preview_candidates(d,size)]

def original_preview(candidates):
    """Return validated original bytes, with smaller variants only as fallback."""
    from PIL import Image
    for url in candidates:
        try:
            p=urlsplit(url)
            if not gb.trusted(url) or p.hostname!="images.gamebanana.com" or not p.path.startswith("/img/"):continue
            with gb.request(url) as response:
                raw=response.read(24*1024**2+1)
            if len(raw)>24*1024**2:continue
            with Image.open(io.BytesIO(raw)) as im:
                if im.width*im.height>32_000_000:continue
                im.verify()
            return raw
        except Exception:continue
    raise ValueError("No available screenshot resolution")

def thumbnail(url,size):
    from PIL import Image,ImageOps
    p=urlsplit(url)
    if not gb.trusted(url) or p.hostname!="images.gamebanana.com" or not p.path.startswith("/img/"):raise ValueError("Invalid preview URL")
    with gb.request(url) as response:
        raw=response.read(8*1024**2+1)
    if len(raw)>8*1024**2:raise ValueError("Image exceeds limit")
    with Image.open(io.BytesIO(raw)) as im:
        if im.width*im.height>16_000_000:raise ValueError("Image exceeds dimension limit")
        ratio=min(size[0]/im.width,size[1]/im.height)
        rgb=im.convert("RGBA").resize((max(1,round(im.width*ratio)),max(1,round(im.height*ratio))),Image.Resampling.LANCZOS)
        result=Image.new("RGB",size,"#202631")
        result.paste(rgb,((size[0]-rgb.width)//2,(size[1]-rgb.height)//2),rgb)
    output=io.BytesIO();result.save(output,format="PNG")
    return output.getvalue()

def info(d):
    category=d.get("_aRootCategory") or d.get("_aSuperCategory") or {}
    sub=d.get("_aSubCategory") or d.get("_aCategory") or {}
    cats=list(dict.fromkeys(x.get("_sName") for x in (category,sub) if x.get("_sName")))
    return {"id":d.get("_idRow"),"name":d.get("_sName","Untitled"),"creator":d.get("_aSubmitter",{}).get("_sName","Not listed"),"category":" / ".join(cats) or "Not listed","likes":d.get("_nLikeCount"),"views":d.get("_nViewCount"),"downloads":d.get("_nDownloadCount"),"version":d.get("_sVersion") or "Not listed","added":date(d.get("_tsDateAdded")),"updated":date(d.get("_tsDateModified")),"description":plain(d.get("_sText") or d.get("_sDescription")),"license":plain(d.get("_sLicense")),"credits":d.get("_aCredits"),"tags":d.get("_aTags",[]),"images":preview_urls(d)}

class Rich(HTMLParser):
    """Safe formatted text rendering: no browser, scripts or remote embeds."""
    def __init__(self,widget):
        super().__init__(convert_charrefs=True);self.widget=widget;self.stack=[];self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in ("script","style","iframe","object"):
            self.skip+=1;return
        if self.skip:return
        if tag in ("p","div","br","li","h1","h2","h3","h4","ul","ol"):self.widget.insert("end","\n")
        if tag=="li":self.widget.insert("end","• ")
        if tag in ("b","strong","em","i","h1","h2","h3","h4","code","pre","a"):
            self.stack.append((tag,{"b":"bold","strong":"bold","em":"italic","i":"italic","code":"code","pre":"code","a":"link"}.get(tag,"heading")))
    def handle_endtag(self,tag):
        if tag in ("script","style","iframe","object"):
            self.skip=max(0,self.skip-1);return
        if self.skip:return
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:self.stack.pop(i);break
        if tag in ("p","div","li","h1","h2","h3","h4"):self.widget.insert("end","\n")
    def handle_data(self,data):
        if not self.skip:self.widget.insert("end",data,tuple(x[1] for x in self.stack))

def render_description(widget,source,palette):
    widget.configure(state="normal");widget.delete("1.0","end")
    widget.tag_configure("bold",font="TVCBodyBold")
    widget.tag_configure("italic",font="TVCBodyItalic")
    widget.tag_configure("heading",font="TVCModTitle",spacing1=5,spacing3=3)
    widget.tag_configure("code",font=("Consolas",10))
    widget.tag_configure("link",foreground=palette["link"],underline=True)
    Rich(widget).feed(str(source)[:200000]);widget.configure(state="disabled")
