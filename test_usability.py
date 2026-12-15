import unittest,tempfile
from pathlib import Path
from library_view import fit_widths,COLUMNS
from manager import Manager
class UsabilityTests(unittest.TestCase):
    def test_fixed_boundary(self):
        for total in (700,900,1200,1550):
            for key in COLUMNS:
                for n in (-1000,10000):
                    result=fit_widths({key:n},total,key)
                    self.assertEqual(sum(result.values()),total)
                    self.assertTrue(all(COLUMNS[k][0]<=v<=COLUMNS[k][1] for k,v in result.items()))
    def test_actual_progress(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);g=p/"game";g.mkdir();(g/"tvc.exe").touch()
            m=Manager(g,p/"data",running=lambda:False)
            d=p/"test/mods/fpack";d.mkdir(parents=True);(d/"a.fpk").write_bytes(b"a")
            m.import_pack(p/"test")["enabled"]=True
            values=[]
            self.assertEqual(m.apply(progress=lambda *v:values.append(v)),1)
            self.assertEqual(values[-1][:2],(3,3));self.assertTrue(any(v[0]==1 and v[1]==3 for v in values))
