"""验证项目版本、JSON 往返、阶段状态与二维/空间编辑隔离。"""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest

PROJECT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(PROJECT/"01_Project_Code"))
sys.path.insert(0,str(PROJECT/"01_Project_Code/hybrid_shell"))
sys.path.insert(0,str(PROJECT/"09_Editable_Montage_Studio/integration"))
from project_data import ProjectData
from state import ProjectStore,RevisionConflict
import bridge

def studio_request(path,value):
    if path=="/api/import/selection":
        return bridge.import_selection(value)
    return bridge.validate(value)

class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory()
        self.data=ProjectData()
        self.store=ProjectStore(self.folder.name,self.data,studio_request)
        self.project=self.store.create("Hybrid test")
        self.ids=list(self.data.records)[:2]

    def tearDown(self):
        self.folder.cleanup()

    def update(self,action,payload=None):
        self.project=self.store.update(self.project["project_id"],self.project["revision"],action,payload or {})
        return self.project

    def compose(self):
        self.update("import_selection",{"selected_record_ids":self.ids})
        self.update("compose_fullframes")

    def test_selection_compose_and_restart(self):
        self.compose()
        self.assertEqual(self.project["state"]["selection"],self.ids)
        self.assertEqual([f["source_scene_id"] for f in self.project["state"]["montage"]["fragments"]],self.ids)
        restarted=ProjectStore(self.folder.name,self.data,studio_request)
        self.assertEqual(restarted.read(self.project["project_id"]),self.project)
        self.assertTrue(all(f["assets"]["mask"] is None for f in self.project["state"]["montage"]["fragments"]))

    def test_spatial_width_preserves_layout_and_visual_edit_keeps_width(self):
        self.compose()
        visual=deepcopy(self.project["state"]["montage"])
        node=next(iter(self.project["state"]["spatial"]["nodes"]))
        self.update("spatial_parameter",dict(node_id=node,parameter="width",value=3.2))
        self.assertEqual(self.project["state"]["montage"],visual)
        edited=deepcopy(visual);edited["fragments"][0]["position"]["x"]+=30
        self.update("import_montage",edited)
        self.assertEqual(self.project["state"]["spatial"]["nodes"][node]["parameters"]["width"],3.2)
        self.assertEqual(self.project["state"]["spatial"]["status"],"needs_validation")

    def test_connections_update_separately_and_tombstones_keep_parameters(self):
        self.compose()
        node=next(iter(self.project["state"]["spatial"]["nodes"]))
        self.update("spatial_parameter",dict(node_id=node,parameter="width",value=2.8))
        montage=deepcopy(self.project["state"]["montage"])
        a,b=montage["fragments"]
        montage["connections"]=[{"id":"link","from":a["fragment_id"],"to":b["fragment_id"],
                                 "kind":"passage","enabled":True,"origin":"authored","attributes":{}}]
        self.update("import_montage",montage)
        self.assertTrue(self.project["state"]["spatial"]["connections"][0]["effective_enabled"])
        montage["fragments"][0]["deleted"]=True
        self.update("import_montage",montage)
        self.assertFalse(self.project["state"]["spatial"]["connections"][0]["effective_enabled"])
        self.assertEqual(self.project["state"]["spatial"]["nodes"][node]["parameters"]["width"],2.8)

    def test_revisions_undo_redo_and_conflicts(self):
        self.compose()
        previous=deepcopy(self.project["state"])
        old_revision=self.project["revision"]
        self.update("rename",{"title":"Changed"})
        self.update("undo")
        self.assertEqual(self.project["state"],previous)
        self.update("redo")
        self.assertEqual(self.project["state"]["title"],"Changed")
        with self.assertRaises(RevisionConflict):
            self.store.update(self.project["project_id"],old_revision,"rename",{"title":"Stale"})

    def test_legacy_and_project_json_import(self):
        legacy=bridge.legacy.generate()
        self.update("import_montage",legacy)
        self.assertEqual(self.project["state"]["montage"]["schema_version"],bridge.legacy.SCHEMA)
        exported=json.loads(json.dumps(self.project))
        self.update("import_project",exported)
        self.assertEqual(self.project["state"]["montage"],legacy)
        self.assertEqual(self.project["state"]["provenance"]["imported_project"]["project_id"],exported["project_id"])

    def test_tagged_montage_accepts_spatial_edits_and_rejects_stale_visual_edits(self):
        self.compose()
        exported=self.store.montage_export(self.project)
        node=next(iter(self.project["state"]["spatial"]["nodes"]))
        self.update("spatial_parameter",dict(node_id=node,parameter="width",value=4))
        exported["fragments"][0]["position"]["x"]+=10
        self.update("import_montage",exported)
        with self.assertRaises(RevisionConflict):
            self.update("import_montage",exported)
        self.assertEqual(self.project["state"]["spatial"]["nodes"][node]["parameters"]["width"],4)

    def test_bad_import_does_not_commit(self):
        before=deepcopy(self.project)
        with self.assertRaises(ValueError):
            self.update("import_selection",{"selected_record_ids":["unknown"]})
        self.assertEqual(self.store.read(before["project_id"]),before)
        self.assertEqual(len(list(Path(self.folder.name).glob("*/project.json"))),1)

if __name__=="__main__":
    unittest.main()
