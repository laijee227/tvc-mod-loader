"""Package tested Windows binaries and clean source from the current commit."""
from pathlib import Path
import argparse, hashlib, io, json, subprocess, sys, zipfile
from manager import VERSION
from release_layout import write_release, verify_release
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("dist/release"))
    args=parser.parse_args()
    root=Path(__file__).resolve().parent
    output=args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    exes=[root/"dist"/"TvC Mod Loader.exe",root/"dist"/"TvC Diagnostics.exe"]
    report=json.loads((root/"build/runtime-check.json").read_text(encoding="utf-8"))
    diag=json.loads((root/"build/diagnostics-check.json").read_text(encoding="utf-8"))
    if not (report["ok"] and report["frozen"] and report["version"]==VERSION and diag["ok"] and diag["frozen"]):raise ValueError("Tested frozen build required")
    if subprocess.check_output(["git","status","--porcelain"],cwd=root).strip():raise ValueError("Commit source before packaging")
    source=subprocess.check_output(["git","archive","--format=zip","HEAD"],cwd=root)
    src=output/"TvC Mod Loader Source.zip"
    with zipfile.ZipFile(io.BytesIO(source)) as z,zipfile.ZipFile(src,"w",zipfile.ZIP_DEFLATED) as out:
        for n in z.namelist():
            if not n.endswith("/"):out.writestr(n,z.read(n))
    licenses={}
    python=Path(sys.base_prefix)
    for label,p in [("Python-LICENSE.txt",python/"LICENSE.txt"),("Tk-license.terms",python/"tcl"/"tk8.6"/"license.terms")]:
        if p.is_file():licenses[label]=p.read_bytes()
    for d in (root/".venv"/"Lib"/"site-packages").glob("*.dist-info"):
        if d.name.lower().startswith(("pillow-","pyinstaller-","pyinstaller_hooks_contrib-")):
            for p in (d/"licenses").rglob("*"):
                if p.is_file():licenses[d.name+"/"+p.relative_to(d/"licenses").as_posix()]=p.read_bytes()
    if not ("Python-LICENSE.txt" in licenses and any(k.startswith("pillow-") for k in licenses)):raise ValueError("Dependency notices missing")
    instructions=f"""TvC Mod Loader {VERSION} - Windows x64 portable alpha

Extract the ZIP to a writable location. Open the TvC Mod Loader folder and run
TvC Mod Loader.exe. Keep the data folder beside the executables. Install 7-Zip
for RAR and 7z archives. Close the game before applying mods.

This is an unofficial, experimental hobby project built with AI assistance
(OpenAI ChatGPT). No game files, game runtime, personal data or mods are included.
The Windows executables are unsigned and may trigger a SmartScreen warning.
Independent clean-machine testing is outstanding. Keep backups.
Optional diagnostics are local only; event recording is off by default.

TvC Stars by ilesraider: https://github.com/kensaiken/TvC-Stars
Earlier private builds used icon artwork obtained from SteamDB; the original
artist and redistribution rights are unverified, so that artwork is omitted.
Source: https://github.com/laijee227/tvc-mod-loader
See third-party notices. Source code licensing is described in the source archive.
"""
    portable=output/"TvC Mod Loader Windows x64.zip"
    write_release(portable,exes,instructions,licenses)
    verify_release(portable,exes)
    with zipfile.ZipFile(src) as z:
        if z.testzip() is not None or any(n.startswith(".git/") for n in z.namelist()):raise ValueError("Invalid source archive")
    def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
    (output/"SHA256SUMS.txt").write_text("\n".join(sha(p)+"  "+p.name for p in (portable,src))+"\n",encoding="utf-8")
    print("Verified release:",VERSION)
    for p in (portable,src,output/"SHA256SUMS.txt"):print(p.name,p.stat().st_size,sha(p))
if __name__=="__main__":main()
