import tempfile, unittest, subprocess, shutil, os, hashlib, io
from pathlib import Path
from unittest.mock import patch
from manager import Manager, safe_parts, atomic_json
from compatibility import detect_games, sevenzip, extract_7z
import gamebanana as gb

class V020(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.root=Path(self.t.name); self.game=self.root/"game"
        (self.game/"juego/DATA/sys").mkdir(parents=True)
        (self.game/"juego/DATA/files/fpack").mkdir(parents=True)
        (self.game/"tvc.exe").touch()
        self.m=Manager(self.game,self.root/"data",running=lambda:False)
    def asset(self,name="pack",data=b"one"):
        p=self.root/name/"fpack/chr/test.fpk";p.parent.mkdir(parents=True);p.write_bytes(data)
        return self.m.import_pack(self.root/name)
    def test_detection(self):
        self.assertIn(self.game,detect_games([self.game]))
    def test_auto_asset(self):
        p=self.asset()
        self.assertEqual(p["types"],["mods"])
        p["enabled"]=True;self.assertEqual(self.m.apply(),1)
        self.assertEqual((self.game/"mods/fpack/chr/test.fpk").read_bytes(),b"one")
    def test_auto_texture(self):
        p=self.root/"pack/load/textures/STKP08/tex1_fake.png";p.parent.mkdir(parents=True);p.write_bytes(b"fake")
        self.assertEqual(self.m.import_pack(self.root/"pack")["types"],["textures"])
    def test_auto_ambiguous(self):
        p=self.root/"bad";p.mkdir();(p/"unknown.bin").write_bytes(b"fake")
        with self.assertRaises(ValueError):self.m.import_pack(p)
    def test_wrapped_mixed(self):
        p=self.root/"pack/deep/release/mods/fpack/a.fpk";p.parent.mkdir(parents=True);p.write_bytes(b"a")
        q=p.parents[2]/"textures/tex1_fake.png";q.parent.mkdir();q.write_bytes(b"b")
        self.assertEqual(self.m.import_pack(self.root/"pack")["types"],["mods","textures"])
    def test_7z_archive(self):
        exe=sevenzip()
        if not exe:self.skipTest("7-Zip unavailable")
        p=self.root/"input/fpack/a.fpk";p.parent.mkdir(parents=True);p.write_bytes(b"asset")
        arc=self.root/"sample.7z"
        subprocess.run([exe,"a",str(arc),"fpack"],cwd=p.parents[1],check=True,capture_output=True)
        pack=self.m.import_pack(arc);self.assertEqual(pack["files"],1)
    def test_rar_archive(self):
        rar=Path(os.environ.get("ProgramFiles","C:/Program Files"))/"WinRAR/Rar.exe"
        if not rar.is_file() or not sevenzip():self.skipTest("RAR fixture writer or 7-Zip unavailable")
        p=self.root/"input/fpack/a.fpk";p.parent.mkdir(parents=True);p.write_bytes(b"asset")
        arc=self.root/"sample.rar"
        subprocess.run([str(rar),"a","-r","-ep1",str(arc),"fpack"],cwd=p.parents[1],check=True,capture_output=True)
        pack=self.m.import_pack(arc,kind="mods");self.assertEqual(pack["files"],1)
    def test_recover_interrupted(self):
        p=self.asset();p["enabled"]=True;self.m.apply()
        old=self.m.state["deployed"];target=self.game/"mods"
        stage=self.game/".tvcmm-test";(stage/"old").mkdir(parents=True)
        new={"game":str(self.game),"transaction":"next","mods":{"fpack/chr/test.fpk":hashlib.sha256(b"two").hexdigest()},"textures":{}}
        atomic_json(stage/"journal.json",{"schema":1,"game":str(self.game),"prior":old,"new":new})
        target.rename(stage/"old/mods")
        (target/"fpack/chr").mkdir(parents=True);(target/"fpack/chr/test.fpk").write_bytes(b"two")
        self.assertEqual(self.m.recover_pending(),["Rolled back interrupted deployment"])
        self.assertEqual((target/"fpack/chr/test.fpk").read_bytes(),b"one");self.assertFalse(stage.exists())
    def test_recover_committed(self):
        p=self.asset();p["enabled"]=True;self.m.apply()
        stage=self.game/".tvcmm-test";stage.mkdir()
        atomic_json(stage/"journal.json",{"schema":1,"game":str(self.game),"prior":{},"new":self.m.state["deployed"]})
        self.assertEqual(self.m.recover_pending(),["Finalised committed deployment"])
    def test_recover_unknown(self):
        p=self.asset();p["enabled"]=True;self.m.apply()
        stage=self.game/".tvcmm-test";stage.mkdir()
        atomic_json(stage/"journal.json",{"schema":1,"game":str(self.game),"prior":{},"new":self.m.state["deployed"]})
        (self.game/"mods/fpack/chr/test.fpk").write_bytes(b"unknown")
        with self.assertRaises(ValueError):self.m.recover_pending()
        self.assertTrue(stage.exists());self.assertEqual((self.game/"mods/fpack/chr/test.fpk").read_bytes(),b"unknown")
    def test_gamebanana_validation(self):
        self.assertEqual(gb.mod_id("https://gamebanana.com/mods/684045"),684045)
        for u in ["https://gamebanana.com.evil.test/mods/1","http://gamebanana.com/mods/1","https://gamebanana.com@evil.test/mods/1"]:
            with self.assertRaises(ValueError):gb.mod_id(u)
    def test_download_checksum(self):
        raw=b"archive"
        f={"_sFile":"a.zip","_idRow":1,"_nFilesize":len(raw),"_sAnalysisState":"done","_sAnalysisResult":"ok","_sAvState":"done","_sAvResult":"clean","_bIsArchived":False,"_sMd5Checksum":hashlib.md5(raw).hexdigest()}
        path=self.root/"a.zip"
        with patch("gamebanana.request",return_value=io.BytesIO(raw)):
            self.assertEqual(gb.download(f,path).read_bytes(),raw)
        path.unlink()
        with patch("gamebanana.request",return_value=io.BytesIO(b"invalid")):
            with self.assertRaises(ValueError):gb.download(f,path)
        self.assertFalse(path.exists())
        f["_sAvResult"]="infected";self.assertFalse(gb.eligible(f))
    def test_download_redirect(self):
        with self.assertRaises(ValueError):gb.Redirect().redirect_request(None,None,302,"",{},"https://example.com/a.zip")
if __name__=="__main__":unittest.main()
