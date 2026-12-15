import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from manager import Manager
from compatibility_audit import scan,overlap,remote_status
from urllib.error import HTTPError
class AuditTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.game=self.root/"game"
        self.disc=self.game/"juego/DATA/files/fpack";self.disc.mkdir(parents=True)
        (self.game/"tvc.exe").write_bytes(b"game1")
        self.m=Manager(self.game,self.root/"data",running=lambda:False)
    def pack(self,name,paths):
        root=self.root/name
        for rel in paths:
            f=root/"mods/fpack"/rel;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b"mod")
        return self.m.import_pack(root)
    def test_changed_and_removed_original(self):
        (self.disc/"a").write_bytes(b"original");(self.disc/"b").write_bytes(b"original")
        p=self.pack("one",["a","b","extra"]);scan(self.m)
        (self.disc/"a").write_bytes(b"changed");(self.disc/"b").unlink()
        (self.game/"tvc.exe").write_bytes(b"game2")
        issues=scan(self.m)[p["id"]]["issues"]
        self.assertIn(("Review","Original asset changed: fpack/a"),issues)
        self.assertIn(("Missing","Original asset removed: fpack/b"),issues)
        self.assertIn(("Unverified","No matching original asset: fpack/extra"),issues)
        self.assertIn(("Review","Game executable changed since first observation"),issues)
        self.assertEqual(scan(self.m)[p["id"]]["issues"],issues)
    def test_update_overlap_only_new_paths(self):
        old=self.pack("old",["a"]);peer=self.pack("peer",["a","b"]);new=self.pack("new",["a","b"])
        old["enabled"]=peer["enabled"]=True;self.m.save()
        rows=overlap(self.m,old["id"],new["id"])
        self.assertEqual(len(rows),1);self.assertIn("new vs peer",rows[0]);self.assertIn("fpack/b",rows[0])
    def test_deprecation_distinguished(self):
        src={"mod_id":1,"file_id":10}
        for d,status in [({"_bIsObsolete":True},"Deprecated"),({"_bIsTrashed":True},"Unavailable"),({"_aGame":{"_idRow":9832},"_aFiles":[{"_idRow":10,"_bIsArchived":True}]},"Archive retired")]:
            with patch("compatibility_audit.gb.api",return_value=d):self.assertEqual(remote_status(src)[0],status)
        with patch("compatibility_audit.gb.api",side_effect=HTTPError("https://gamebanana.com",404,"missing",{},None)):
            self.assertEqual(remote_status(src)[0],"Unavailable")
        with patch("compatibility_audit.gb.api",side_effect=HTTPError("https://gamebanana.com",503,"busy",{},None)):
            self.assertEqual(remote_status(src)[0],"Check failed")
