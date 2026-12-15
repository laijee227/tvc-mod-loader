import tempfile,unittest,zipfile,hashlib,copy
from pathlib import Path
from manager import Manager
from library_actions import reorder,candidates,activate_update
from archive_store import Downloads
from advanced import create,switch

def pack(i,enabled=True):
    return {"id":str(i),"enabled":enabled,"name":str(i),"source":{"mod_id":123,"file_id":i,"file_date":100,"md5":("a" if i==1 else "b")*32}}
class LibraryWorkflowTests(unittest.TestCase):
    def test_reorder_selected_preserves_relative_order(self):
        state={"packs":[pack(i) for i in range(1,6)]}
        self.assertTrue(reorder(state,["2","3"],"5",True))
        self.assertEqual([p["id"] for p in state["packs"]],["1","4","5","2","3"])
        self.assertFalse(reorder(state,["2","3"],"2"))
    def test_update_replaces_profile_references_not_deployment(self):
        with tempfile.TemporaryDirectory() as t:
            m=Manager(Path(t)/"game",Path(t)/"data",running=lambda:False)
            old,new=pack(1),pack(2,False)
            m.state["packs"]=[old,new]
            m.save();create(m.state,"Test",True);m.save()
            deployment={"mods":{"file":"original"}}
            m.state["deployed"]=copy.deepcopy(deployment)
            activate_update(m,"1","2")
            self.assertFalse(old["enabled"]);self.assertTrue(new["enabled"])
            self.assertEqual(old["superseded_by"],"2")
            for profile in m.state["profiles"].values():
                self.assertIn("2",profile["enabled"]);self.assertNotIn("1",profile["enabled"])
            self.assertEqual(m.state["deployed"],deployment)
    def test_candidates_require_changed_archive(self):
        base={"_sFile":"mod.zip","_nFilesize":8,"_sAnalysisState":"done","_sAnalysisResult":"ok","_sAvState":"done","_sAvResult":"clean","_bIsArchived":False}
        files=[dict(base,_idRow=1,_tsDateAdded=100,_sMd5Checksum="a"*32),dict(base,_idRow=2,_tsDateAdded=200,_sMd5Checksum="b"*32),dict(base,_idRow=3,_tsDateAdded=200,_sMd5Checksum="a"*32)]
        self.assertEqual([x["_idRow"] for x in candidates(pack(1),{"_idRow":123,"_aFiles":files})],[2])
