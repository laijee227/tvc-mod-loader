import unittest
from layout import flow_positions

class FlowTests(unittest.TestCase):
    def test_wrap_preserves_order(self):
        self.assertEqual(flow_positions(100,[40,40,40],5),[[0,1],[2]])
    def test_exact_fit(self):
        self.assertEqual(flow_positions(90,[40,45],5),[[0,1]])
    def test_oversize_control_owns_row(self):
        self.assertEqual(flow_positions(50,[80,30,10],5),[[0],[1,2]])
    def test_empty(self):
        self.assertEqual(flow_positions(100,[],5),[])

class CompactDisplayTests(unittest.TestCase):
    def test_counts(self):
        from layout import compact_count
        self.assertEqual([compact_count(n) for n in (None,0,999,1000,1234,1234567)],["—","0","999","1K","1.2K","1.2M"])
    def test_text_fits(self):
        from layout import fit_text
        class Font:
            def measure(self,text):return len(text)
        self.assertEqual(fit_text("longer than allowed",Font(),6),"longe…")
        self.assertEqual(fit_text("ok",Font(),2),"ok")
    def test_download_groups(self):
        from layout import download_group
        self.assertEqual(download_group("Queued"),"active")
        self.assertEqual(download_group("Download failed"),"attention")
        self.assertEqual(download_group("Downloaded"),"attention")
        self.assertEqual(download_group("Imported (disabled)"),"completed")
