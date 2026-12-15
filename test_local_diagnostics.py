import unittest,tempfile,json
from pathlib import Path
from local_diagnostics import event,events,snapshot,redacted_report,category

class DiagnosticsTests(unittest.TestCase):
    def test_opt_in_and_allowlist(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            event(p,False,"session","started");self.assertFalse((p/"diagnostics").exists())
            event(p,True,"secret path","failed");self.assertFalse((p/"diagnostics").exists())
            event(p,True,"download","ok",.25)
            self.assertEqual(events(p)[0]["duration_ms"],250)
            report=redacted_report(snapshot(p,p))
            self.assertNotIn("locations",report)
            self.assertNotIn(str(p),json.dumps(report))
    def test_read_only(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);snapshot(p,p);self.assertEqual(list(p.iterdir()),[])
    def test_categories(self):
        self.assertEqual(category("Downloading private filename"),"download")
        self.assertEqual(category("Unknown private info"),"operation")
