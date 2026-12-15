import hashlib,tempfile,unittest,zipfile
from pathlib import Path
from manager import Manager
from archive_store import Downloads, readme_map
from workspace import settings_read
class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup)
        self.root=Path(self.t.name);self.game=self.root/"game";self.disc=self.game/"juego/DATA/files/fpack/chr/rol";self.disc.mkdir(parents=True)
        (self.disc/"0000.fpk").write_bytes(b"original")
        (self.game/"tvc.exe").touch()
        self.m=Manager(self.game,self.root/"data",running=lambda:False);self.d=Downloads(self.m.data)
    def archive(self,readme):
        temp=self.root/"source.zip"
        with zipfile.ZipFile(temp,"w") as z:
            z.writestr("Roll costume/0000.fpk",b"replacement")
            if readme:z.writestr("Roll costume/read me.txt",readme)
        b=temp.read_bytes()
        row=self.d.add({"_sFile":"roll.zip","_idRow":1,"_nFilesize":len(b),"_sMd5Checksum":hashlib.md5(b).hexdigest()},{"_idRow":2,"_sName":"Roll"})
        self.d.path(row).write_bytes(b)
        row["status"]="Downloaded";self.d.save();return row
    def test_readme_auto_and_retained(self):
        row=self.archive("fpack/chr/rol/0000.fpk")
        pack=self.d.import_row(row,self.m)
        self.assertFalse(pack["enabled"])
        self.assertEqual((self.m.package_path(pack["id"])/"mods/fpack/chr/rol/0000.fpk").read_bytes(),b"replacement")
        self.assertEqual((self.disc/"0000.fpk").read_bytes(),b"original")
        self.assertFalse((self.game/"mods").exists())
        self.assertTrue(self.d.path(row).exists())
        self.assertEqual(Downloads(self.m.data).rows[0]["status"],"Imported (disabled)")
    def test_unknown_retained_and_manual(self):
        row=self.archive(None)
        with self.assertRaises(ValueError):self.d.import_row(row,self.m)
        self.assertTrue(self.d.path(row).exists())
        self.assertIn("0000.fpk",self.d.inspect(row))
        pack=self.d.import_row(row,self.m,"fpack/chr/rol")
        self.assertFalse(pack["enabled"])
    def test_wrong_path(self):
        row=self.archive("fpack/chr/incorrect/0000.fpk")
        with self.assertRaises(ValueError):self.d.import_row(row,self.m)
        with self.assertRaises(ValueError):self.d.import_row(row,self.m,"fpack/chr/incorrect")
        self.assertTrue(self.d.path(row).exists())
    def test_ambiguous_readme(self):
        other=self.game/"juego/DATA/files/fpack/chr/ryu";other.mkdir();(other/"0000.fpk").write_bytes(b"original2")
        row=self.archive("fpack/chr/rol/0000.fpk\nfpack/chr/ryu/0000.fpk")
        with self.assertRaises(ValueError):self.d.import_row(row,self.m)
    def test_tamper(self):
        row=self.archive(None);self.d.path(row).write_bytes(b"tampered")
        with self.assertRaises(ValueError):self.d.inspect(row)
if __name__=="__main__":unittest.main()
