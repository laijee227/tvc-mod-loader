import tempfile, unittest, json
from pathlib import Path
from unittest.mock import patch
from metadata import info, plain, preview_urls
from workspace import settings_read, DEFAULTS
class MetadataTests(unittest.TestCase):
    def test_metadata_missing_counts(self):
        a=info({"_idRow":1,"_sName":"Test","_nLikeCount":0})
        self.assertEqual(a["likes"],0);self.assertIsNone(a["downloads"])
        self.assertEqual(a["version"],"Not listed")
    def test_plain_html(self):
        self.assertEqual(plain("<p>Hello &amp; welcome</p><script>bad()</script>"),"Hello & welcome")
    def test_preview_origin(self):
        d={"_aPreviewMedia":{"_aImages":[{"_sBaseUrl":"https://images.gamebanana.com/img/ss/mods","_sFile220":"valid.jpg"},{"_sBaseUrl":"https://bad.example/img/ss/mods","_sFile220":"evil.jpg"},{"_sBaseUrl":"https://images.gamebanana.com/img/ss/mods","_sFile220":"../unsafe.jpg"}]}}
        self.assertEqual(preview_urls(d),["https://images.gamebanana.com/img/ss/mods/valid.jpg"])
    def test_categories(self):
        self.assertEqual(info({"_aRootCategory":{"_sName":"Skins"},"_aSubCategory":{"_sName":"Roll"}})["category"],"Skins / Roll")
    def test_settings_validation(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"settings.json"
            p.write_text(json.dumps({"start_page":"bad","sort":"invalid","thumbnails":False,"confirm_apply":"no"}))
            x=settings_read(p);self.assertFalse(x["thumbnails"]);self.assertTrue(x["confirm_apply"]);self.assertEqual(x["start_page"],"Library")
            p.write_text("{broken")
            self.assertEqual(settings_read(p),DEFAULTS)
if __name__=="__main__":unittest.main()
