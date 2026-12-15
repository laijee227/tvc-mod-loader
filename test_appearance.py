import unittest
from ui import BASE,THEMES,build,palette_for,luminance,contrast
from library_view import COLUMNS,bounded,widths,ordered_ids
class FakeTree:
    rows={"a":{"name":"Zebra","files":"2"},"b":{"name":"Alpha","files":"10"},"c":{"name":"Beta","files":"1"}}
    def get_children(self):return tuple(self.rows)
    def set(self,i,k):return self.rows[i][k]
class AppearanceTests(unittest.TestCase):
    def test_all_palettes_contrast(self):
        for colors in list(BASE.values())+[("#ffffff","#000000","#888888")]:
            p=build(*colors)
            for bg,fg in [("bg","text"),("panel","panel_text"),("accent","accent_text")]:
                a,b=sorted([luminance(p[bg]),luminance(p[fg])])
                self.assertGreaterEqual((b+.05)/(a+.05),4.5)
    def test_custom_validation(self):
        with self.assertRaises(ValueError):build("#bad","#000000","#ffffff")
        self.assertEqual(palette_for({"theme":"Custom","custom_colors":{"bg":"#bad"}}),palette_for({"theme":"Dark"}))
        self.assertEqual(palette_for({"theme":"Custom","custom_colors":{"bg":"#ffffff","panel":"#000000","accent":"#123456"}})["accent"],"#123456")
    def test_bounds(self):
        for k,(lo,hi,default) in COLUMNS.items():
            self.assertEqual(bounded(k,-9000),lo);self.assertEqual(bounded(k,9000),hi)
            self.assertEqual(bounded(k,"oops"),default)
        self.assertEqual(widths({"name":0})["name"],COLUMNS["name"][0])
    def test_sort_is_view_only(self):
        t=FakeTree()
        self.assertEqual(ordered_ids(t,"name",True),["b","c","a"])
        self.assertEqual(ordered_ids(t,"files",False),["b","a","c"])
        self.assertEqual(t.get_children(),("a","b","c"))

class FontScaleTests(unittest.TestCase):
    def test_scale_limits(self):
        from typography import normalize_scale
        self.assertEqual(normalize_scale(0),85)
        self.assertEqual(normalize_scale(500),135)
        self.assertEqual(normalize_scale(120),120)
        self.assertEqual(normalize_scale('bad'),110)
