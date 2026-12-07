"""只测试本次整合：项目选择、自动组合、旧图层保留与代理边界。"""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).parent))
import test_state as fixtures
from state import RevisionConflict
from module_proxy import proxy_request

class WorkflowTests(unittest.TestCase):
    def setUp(self):fixtures.ProjectTests.setUp(self)
    def tearDown(self):fixtures.ProjectTests.tearDown(self)
    def update(self,*args,**kwargs):return fixtures.ProjectTests.update(self,*args,**kwargs)
    def prepare(self,ids):
        self.update('set_selection',{'selected_record_ids':ids});self.update('prepare_compose')
    def test_fresh_three_sources_and_saved_edits(self):
        ids=list(self.data.records)[20:23];self.prepare(ids)
        self.assertEqual([f['source_scene_id'] for f in self.project['state']['montage']['fragments']],ids)
        montage=deepcopy(self.project['state']['montage']);montage['fragments'][0]['position']['x']+=77
        self.update('import_montage',montage);revision=self.project['revision'];self.update('prepare_compose')
        self.assertEqual(self.project['state']['montage'],montage)
        self.assertEqual(self.project['revision'],revision)
        self.assertEqual(self.store.read(self.project['project_id'])['state']['selection'],ids)
    def test_selection_changes_keep_authored_layers_only(self):
        ids=list(self.data.records)[30:34];self.prepare(ids[:3])
        montage=deepcopy(self.project['state']['montage']);montage['fragments'][0]['rotation']=17
        self.update('import_montage',montage);self.prepare(ids[2:])
        sources={f['source_scene_id'] for f in self.project['state']['montage']['fragments']}
        self.assertEqual(sources,{ids[0],ids[2],ids[3]})
        self.assertEqual(next(f for f in self.project['state']['montage']['fragments'] if f['source_scene_id']==ids[0])['rotation'],17)
    def test_clear_all_no_demo_fallback_and_stale_write(self):
        ids=list(self.data.records)[40:43];self.prepare(ids);old=self.project['revision']
        self.prepare([]);self.assertIsNone(self.project['state']['montage'])
        with self.assertRaises(RevisionConflict):self.store.update(self.project['project_id'],old,'set_selection',{'selected_record_ids':ids})
    def test_proxy_path_and_unknown_selection_rejected(self):
        before=deepcopy(self.project)
        with self.assertRaises(ValueError):self.update('set_selection',{'selected_record_ids':['unknown']})
        self.assertEqual(self.store.read(before['project_id']),before)
        for path in ['/../project.json','/api/../../secret','/admin']:
            with self.assertRaises(ValueError):proxy_request('archive','http://127.0.0.1:8880',path)
if __name__=='__main__':unittest.main()
