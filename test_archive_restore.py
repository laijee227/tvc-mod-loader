import tempfile,unittest,hashlib
from pathlib import Path
from archive_store import Downloads

class RestoreTests(unittest.TestCase):
    def test_restore_and_missing_detection(self):
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder);store=Downloads(base/"data");data=b"original"
            row=store.add({"_sFile":"test.zip","_idRow":2,"_nFilesize":len(data),"_sMd5Checksum":hashlib.md5(data,usedforsecurity=False).hexdigest()},{"_sName":"Example","_idRow":1},status="Queued")
            self.assertFalse(store.missing(row))
            row["status"]="Imported (disabled)"
            self.assertTrue(store.missing(row))
            file=base/"moved.zip";file.write_bytes(b"wrong!!!")
            with self.assertRaises(ValueError):store.restore(row,file)
            self.assertFalse(store.path(row).exists())
            file.write_bytes(data);store.restore(row,file)
            self.assertFalse(store.missing(row));self.assertEqual(store.verified(row).read_bytes(),data)
            self.assertEqual(file.read_bytes(),data)
            with self.assertRaises(ValueError):store.restore(row,file)
