import tempfile, unittest, zipfile
from pathlib import Path
from manager import Manager, safe_parts
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.game=self.root/"game"
        self.game.mkdir()
        (self.game/"tvc.exe").touch()
        self.m=Manager(self.game,self.root/"data",running=lambda:False)
    def pack(self,name,rel="fpack/chr/a.fpk",content=b"test"):
        p=self.root/name/"mods"/rel
        p.parent.mkdir(parents=True)
        p.write_bytes(content)
        pack=self.m.import_pack(self.root/name)
        pack["enabled"]=True
        self.m.save()
        return pack
    def test_deploy_disable(self):
        p=self.pack("one")
        self.assertEqual(self.m.apply(),1)
        self.assertEqual((self.game/"mods/fpack/chr/a.fpk").read_bytes(),b"test")
        p["enabled"]=False
        self.assertEqual(self.m.apply(),0)
        self.assertFalse((self.game/"mods").exists())
    def test_unmanaged(self):
        self.pack("one")
        p=self.game/"mods/a"
        p.parent.mkdir()
        p.write_bytes(b"original")
        with self.assertRaises(ValueError): self.m.apply()
        self.assertEqual(p.read_bytes(),b"original")
    def test_conflict(self):
        self.pack("one")
        self.pack("two")
        with self.assertRaises(ValueError): self.m.apply()
    def test_zip_traversal(self):
        p=self.root/"bad.zip"
        with zipfile.ZipFile(p,"w") as z:z.writestr("../outside.txt","bad")
        with self.assertRaises(ValueError):self.m.import_pack(p)
        self.assertFalse((self.root/"outside.txt").exists())
    def test_running(self):
        self.pack("one")
        self.m.running=lambda:True
        with self.assertRaises(ValueError): self.m.apply()
    def test_texture_preservation(self):
        base=self.game/"textures"
        base.mkdir()
        (base/"tex1_original.png").write_bytes(b"original")
        p=self.root/"pack/textures/tex1_new.png"
        p.parent.mkdir(parents=True);p.write_bytes(b"texture")
        self.m.import_pack(p.parent.parent)["enabled"]=True
        self.assertEqual(self.m.apply(),1)
        self.assertEqual((base/"tex1_original.png").read_bytes(),b"original")
        self.assertTrue((base/"TVC Mod Manager/tex1_new.png").exists())
    def test_texture_collision(self):
        base=self.game/"textures"
        base.mkdir()
        (base/"tex1_same.png").write_bytes(b"original")
        p=self.root/"pack/textures/tex1_same.png"
        p.parent.mkdir(parents=True);p.write_bytes(b"texture")
        self.m.import_pack(p.parent.parent)["enabled"]=True
        with self.assertRaises(ValueError):self.m.apply()
    def test_changed_managed_file(self):
        self.pack("one")
        self.m.apply()
        p=self.game/"mods/fpack/chr/a.fpk"
        p.write_bytes(b"manual edit")
        with self.assertRaises(ValueError):self.m.apply()
        self.assertEqual(p.read_bytes(),b"manual edit")
if __name__=="__main__":unittest.main()
