"""Public Windows release layout. No private application data is read."""
import hashlib,zipfile
from pathlib import Path
ROOT="TvC Mod Loader/"
EXECUTABLES=("TvC Mod Loader.exe","TvC Diagnostics.exe")
DATA_DIRS=("data/","data/mod library/","data/downloads/","data/diagnostics/","data/fonts/")

def sha256(data):return hashlib.sha256(data).hexdigest()

def write_release(output,executables,instructions,notices):
    paths={Path(p).name:Path(p) for p in executables}
    if set(paths)!=set(EXECUTABLES):raise ValueError("Expected two canonical executables")
    with zipfile.ZipFile(output,"w",zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        z.writestr(ROOT,"")
        for name in DATA_DIRS:z.writestr(ROOT+name,"")
        checks=[]
        for name in EXECUTABLES:
            data=paths[name].read_bytes()
            z.writestr(ROOT+name,data);checks.append(sha256(data)+"  "+name)
        z.writestr(ROOT+"README.txt",instructions)
        for name,data in notices.items():
            parts=name.split("/")
            if any(not x or x in (".","..") or "\\" in x or ":" in x for x in parts):raise ValueError("Unsafe notice path")
            z.writestr(ROOT+"third-party notices/"+name,data)
        z.writestr(ROOT+"SHA256SUMS.txt","\n".join(checks)+"\n")

def verify_release(output,executables):
    paths={Path(p).name:Path(p) for p in executables}
    with zipfile.ZipFile(output) as z:
        names=z.namelist()
        assert z.testzip() is None and len(names)==len(set(names))
        assert all(n.startswith(ROOT) for n in names)
        assert set(n for n in names if n.startswith(ROOT+"data/"))=={ROOT+n for n in DATA_DIRS}
        assert all(ROOT+n in names for n in (*EXECUTABLES,"README.txt","SHA256SUMS.txt"))
        assert all(z.read(ROOT+n)==paths[n].read_bytes() for n in EXECUTABLES)
        checks=z.read(ROOT+"SHA256SUMS.txt").decode("utf-8").splitlines()
        assert checks==[sha256(paths[n].read_bytes())+"  "+n for n in EXECUTABLES]
