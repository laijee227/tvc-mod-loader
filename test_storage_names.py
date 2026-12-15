import unittest,tempfile,hashlib,json
from pathlib import Path
from manager import Manager,atomic_json,tree
from archive_store import Downloads
from storage_names import folder_name

class StorageTests(unittest.TestCase):
    def test_legacy_migration_preserves_identity_and_archive(self):
        with tempfile.TemporaryDirectory() as t:
            base=Path(t);game=base/"game";game.mkdir();(game/"tvc.exe").touch()
            m=Manager(game,base/"data",running=lambda:False)
            src=base/"src";src.mkdir();(src/"asset.fpk").write_bytes(b"asset")
            pack=m.import_pack(src,kind="mods",name="Roll / Costume")
            pack["enabled"]=True;m.save()
            named=m.package_path(pack["id"]);legacy=m.packages/pack["id"];named.rename(legacy)
            d=Downloads(m.data);content=b"archive"
            row=d.add({"_sFile":"mod.zip","_idRow":1,"_nFilesize":len(content),"_sMd5Checksum":hashlib.md5(content).hexdigest()},{"_sName":"Roll / Costume","_idRow":2},status="Imported (disabled)")
            d.path(row).write_bytes(content);d.path(row).parent.rename(d.root/row["id"])
            row["package_id"]=pack["id"];d.save()
            before=json.loads(m.state_file.read_text())
            planned={k:{a:v[2] for a,v in files.items()} for k,files in m.plan().items()}
            m.migrate_storage();d=Downloads(m.data)
            self.assertEqual(m.state,before)
            self.assertEqual({k:{a:v[2] for a,v in files.items()} for k,files in m.plan().items()},planned)
            self.assertEqual(d.verified(d.rows[0]).read_bytes(),content)
            self.assertTrue(d.path(d.rows[0]).is_relative_to(m.package_path(pack["id"])/"Archives"))
            self.assertFalse(legacy.exists());self.assertFalse((d.root/row["id"]).exists())
            m.migrate_storage();d.migrate_storage()
            self.assertEqual(m.state,before)
    def test_name_safety_and_collision(self):
        a={"id":"a"*32,"name":"CON.txt"}
        b={"id":"b"*32,"name":"CON.txt"}
        self.assertTrue(folder_name(a).startswith("Mod - "))
        self.assertNotEqual(folder_name(a),folder_name(b))
        with self.assertRaises(ValueError):folder_name({"id":"../escape","name":"x"})
