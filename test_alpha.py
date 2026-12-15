import unittest,tempfile,json
from pathlib import Path
from colour_picker import hsv_hex,hex_hsv
from skins import validate_skin,read_skin,load_skins
from release_channels import eligible_releases,version_key
class AlphaTests(unittest.TestCase):
    def test_colour_roundtrip(self):
        for c in ("#000000","#FFFFFF","#C28C40","#507AB5","#00FF00"):
            self.assertEqual(hsv_hex(*hex_hsv(c)),c)
    def test_skin_schema(self):
        raw={"schema":1,"name":"Test","colors":{"bg":"#112233","panel":"#223344","accent":"#445566"}}
        self.assertEqual(validate_skin(raw),raw)
        for bad in (dict(raw,script="x"),dict(raw,name="../x"),dict(raw,colors={"bg":"#bad","panel":"#112233","accent":"#334455"})):
            with self.assertRaises(ValueError):validate_skin(bad)
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"skin.tvcskin";p.write_text(json.dumps(raw));self.assertEqual(read_skin(p),raw)
            p.write_bytes(b"x"*16385)
            with self.assertRaises(ValueError):read_skin(p)
    def test_release_filter(self):
        rows=[{"tag_name":tag,"prerelease":"-" in tag} for tag in ("v0.4.0","v0.5.0-beta.1","v0.5.0-dev.2","v0.5.0-alpha.1","v0.3.5","nonsense")]+[{"tag_name":"v9.0.0","draft":True}]
        self.assertEqual(eligible_releases(rows,"Stable","0.4.0-alpha.1"),["v0.4.0"])
        self.assertEqual(eligible_releases(rows,"Beta","0.4.0-alpha.1"),["v0.5.0-beta.1","v0.4.0"])
        self.assertEqual(len(eligible_releases(rows,"Developer","0.4.0-alpha.1")),4)
