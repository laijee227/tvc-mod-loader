import tempfile,unittest,hashlib,zipfile
from pathlib import Path
from archive_store import Downloads
class QueueRecordsTests(unittest.TestCase):
    def test_queue_survives_restart_and_inflight_marked_interrupted(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);q=Downloads(root)
            f={"_sFile":"mod.zip","_idRow":1,"_nFilesize":1,"_sMd5Checksum":"a"*32}
            d={"_sName":"Mod","_idRow":2}
            a=q.add(f,d,status="Queued");b=q.add(f,d,status="Downloading")
            rows=Downloads(root).rows
            self.assertEqual([r["status"] for r in rows],["Queued","Interrupted"])
            self.assertEqual(rows[0]["id"],a["id"])
            self.assertTrue(q.path(a).parent.is_dir())
