import tempfile,unittest,json
from pathlib import Path
from manager import Manager
from local_import import import_loose
from typography import PRESETS
from workspace import settings_read
class LibraryImportTests(unittest.TestCase):
    def test_loose_asset(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);game=p/"game";disc=game/"juego/DATA/files/fpack/chr/rol";disc.mkdir(parents=True)
            (disc/"0000.fpk").write_bytes(b"original")
            f=p/"0000.fpk";f.write_bytes(b"mod")
            m=Manager(game,p/"data",running=lambda:False)
            pack=import_loose(m,[f],"fpack/chr/rol")
            self.assertFalse(pack["enabled"])
            self.assertEqual((m.package_path(pack["id"])/"mods/fpack/chr/rol/0000.fpk").read_bytes(),b"mod")
            self.assertEqual((disc/"0000.fpk").read_bytes(),b"original")
            with self.assertRaises(ValueError):import_loose(m,[f],"../bad")
            with self.assertRaises(ValueError):import_loose(m,[f,f],"fpack/chr/rol")
    def test_typography_settings(self):
        self.assertEqual(PRESETS["Signature mix"],("Unbounded","Michroma","Sora","Exo 2"))
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"settings.json"
            p.write_text(json.dumps({"typography":"Space Grotesk"}))
            self.assertEqual(settings_read(p)["typography"],"Space Grotesk")
            p.write_text(json.dumps({"typography":"invalid"}))
            self.assertEqual(settings_read(p)["typography"],"Michroma / Sora")
