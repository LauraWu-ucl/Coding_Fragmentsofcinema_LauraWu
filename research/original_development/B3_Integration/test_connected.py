# 只验证新增适配接口；不运行全套测试或修改用户项目。
from pathlib import Path
from copy import deepcopy
import sys,json,tempfile,unittest
R=Path('/Users/wudi/Desktop/skills/Fragments_of_Cinema');sys.path[:0]=[str(R/'01_Project_Code/hybrid_shell'),str(R/'01_Project_Code')]
from project_data import ProjectData
from state import ProjectStore,RevisionConflict
from connected_worlds import ConnectedWorlds
class Checks(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.store=ProjectStore(self.root/'projects',ProjectData(),None);self.service=ConnectedWorlds(self.store,self.root/'connected');info=json.loads(Path(__file__).with_name('acceptance.json').read_text());d=json.loads((R/'05_Exports/Hybrid_Projects'/info['project_id']/'project.json').read_text());self.pid=d['project_id'];folder=self.store.folder(self.pid);folder.mkdir();self.store.write(folder/'project.json',d);self.d=d
 def tearDown(self):self.tmp.cleanup()
 def test_three_fresh_canvases_and_no_source_writes(self):
  before=(self.store.folder(self.pid)/'project.json').read_bytes();status=self.service.status(self.pid);self.assertEqual(len(status['canvases']),3);self.assertTrue(all(c['ready'] for c in status['canvases']));self.service.input(self.pid,status['canvases'][0]['canvas_id']);self.assertEqual(before,(self.store.folder(self.pid)/'project.json').read_bytes())
 def test_ownership_invalid_paths_and_stale_proposal(self):
  with self.assertRaises(ValueError):self.service.status('../../project')
  with self.assertRaises(ValueError):self.service.input(self.pid,'canvas:'+str(__import__('uuid').uuid4()))
  with self.assertRaises(ValueError):self.service.propose({'project_id':self.pid,'revision':0,'ordered':None})
  with self.assertRaises(RevisionConflict):self.service.propose({'project_id':self.pid,'revision':-1,'ordered':[{}, {}, {}],'length':7.2})
 def test_deleted_missing_and_outdated_canvases(self):
  s=self.d['state'];s['canvases'][0]['state']['translation'].pop('architectural_assembly');s['canvases'][1]['state']['montage']['fragments'][0]['position']['x']+=30;self.store.write(self.store.folder(self.pid)/'project.json',self.d);status=self.service.status(self.pid);self.assertFalse(status['canvases'][0]['ready']);self.assertFalse(status['canvases'][1]['ready']);self.assertTrue(status['canvases'][2]['ready'])
 def test_reused_resources(self):
  source,mime=self.service.static('/connected/minimap.mjs');self.assertIn(b'createMinimap',source);self.assertNotIn(b"$('straight-layout')",source)
  self.assertIsNone(self.service.static('/connected/../../state.py'))
  source,_=self.service.static('/connected/playable.mjs');self.assertIn(b"'/connected/controller.mjs'",source)
if __name__=='__main__':unittest.main()
