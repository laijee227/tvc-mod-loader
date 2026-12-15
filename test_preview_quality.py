import io, unittest
from unittest.mock import patch
from PIL import Image
from metadata import preview_candidates, original_preview
class PreviewQualityTests(unittest.TestCase):
    def test_original_first_for_every_image(self):
        d={"_aPreviewMedia":{"_aImages":[{"_sBaseUrl":"https://images.gamebanana.com/img/ss/mods","_sFile":"full.jpg","_sFile530":"medium.jpg","_sFile100":"small.jpg"},{"_sBaseUrl":"https://images.gamebanana.com/img/ss/mods","_sFile":"second.jpg","_sFile100":"tiny.jpg"}]}}
        rows=preview_candidates(d,"original")
        self.assertTrue(rows[0][0].endswith("/full.jpg"))
        self.assertTrue(rows[1][0].endswith("/second.jpg"))
        self.assertTrue(preview_candidates(d,100)[0][0].endswith("/small.jpg"))
    def test_fallback_preserves_resolution(self):
        stream=io.BytesIO();Image.new("RGB",(1920,1080)).save(stream,format="PNG");raw=stream.getvalue()
        urls=["https://images.gamebanana.com/img/ss/mods/full.jpg","https://images.gamebanana.com/img/ss/mods/fallback.jpg"]
        with patch("metadata.gb.request",side_effect=[OSError("unavailable"),io.BytesIO(raw)]):
            result=original_preview(urls)
        self.assertEqual(result,raw)
        with Image.open(io.BytesIO(result)) as im:self.assertEqual(im.size,(1920,1080))
