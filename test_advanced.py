import tempfile,unittest,zipfile,hashlib
from pathlib import Path
from manager import Manager,tree,atomic_json
from advanced import create,switch,policy,conflicts,parse_uri,enqueue
from archive_store import Downloads
class V030(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup)
        self.root=Path(self.t.name);self.game=self.root/"game";self.game.mkdir()
        (self.game/"tvc.exe").touch()
        self.m=Manager(self.game,self.root/"data",running=lambda:False)
    def pack(self,name,data):
        p=self.root/name/"mods/fpack/chr/rol/0000.fpk";p.parent.mkdir(parents=True);p.write_bytes(data)
        x=self.m.import_pack(self.root/name);x["enabled"]=True;self.m.save();return x
    def test_profile_isolation_and_restart(self):
        a=self.pack("one",b"one");create(self.m.state,"Vanilla",False);self.m.save()
        self.assertFalse(self.m.state["packs"][0]["enabled"])
        switch(self.m.state,"Default");self.m.save();self.assertTrue(self.m.state["packs"][0]["enabled"])
        other=Manager(self.game,self.root/"data",running=lambda:False)
        switch(other.state,"Vanilla");self.assertFalse(other.state["packs"][0]["enabled"])
    def test_profile_clone(self):
        a=self.pack("one",b"one");create(self.m.state,"Copy");self.m.save()
        self.assertTrue(self.m.state["packs"][0]["enabled"]);self.assertEqual(self.m.state["active_profile"],"Copy")
        with self.assertRaises(ValueError):create(self.m.state,"copy")
    def test_priority_and_inspect(self):
        a=self.pack("one",b"one");b=self.pack("two",b"two")
        self.assertEqual(len(conflicts(self.m,tree)),1)
        with self.assertRaises(ValueError):self.m.apply()
        self.m.state["profiles"]["Default"]["policy"]="priority";self.m.save()
        self.assertEqual(self.m.apply(),1)
        p=self.game/"mods/fpack/chr/rol/0000.fpk"
        self.assertEqual(p.read_bytes(),b"two")
        self.m.state["packs"].reverse();self.m.save();self.m.apply();self.assertEqual(p.read_bytes(),b"one")
    def test_priority_preserves_unmanaged(self):
        self.pack("one",b"one");self.m.state["profiles"]["Default"]["policy"]="priority"
        p=self.game/"mods/unmanaged.bin";p.parent.mkdir();p.write_bytes(b"original")
        with self.assertRaises(ValueError):self.m.apply()
        self.assertEqual(p.read_bytes(),b"original")
    def test_protocol(self):
        self.assertEqual(parse_uri("tvcstarsmod://mod/684045"),(684045,None))
        self.assertEqual(parse_uri("tvcstarsmod://https://gamebanana.com/dl/1722521,Mod,684045"),(684045,1722521))
        for uri in ["https://gamebanana.com/mods/1","tvcstarsmod://https://evil.example/dl/1,Mod,1","tvcstarsmod://mod/1?run=cmd","tvcstarsmod://mod/0","tvcstarsmod://mod/1%0a"]:
            with self.assertRaises(ValueError):parse_uri(uri)
        enqueue(self.root/"data","tvcstarsmod://mod/684045",atomic_json)
        self.assertEqual(len(list((self.root/"data/inbox").glob("*.json"))),1)
    def test_interrupted_download(self):
        store=Downloads(self.root/"data")
        f={"_sFile":"a.zip","_idRow":3,"_nFilesize":5,"_sMd5Checksum":"a"*32,"_tsDateAdded":123}
        r=store.add(f,{"_idRow":1,"_sName":"Test"})
        self.assertEqual(Downloads(self.root/"data").rows[0]["status"],"Interrupted")
if __name__=="__main__":unittest.main()
