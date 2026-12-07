"""真实跨影片实例的三维参数保存必须保持二维蒙太奇、来源和版本保护。"""
from copy import deepcopy
import json
from pathlib import Path
import sys,tempfile,unittest
sys.path[:0]=[str(Path(__file__).parents[1]),str(Path(__file__).parents[2])]
from state import ProjectStore,RevisionConflict
from project_data import ProjectData
import translation
ROOT=Path(__file__).resolve().parents[3]
class TranslationTests(unittest.TestCase):
 def setUp(self):
  self.original=json.loads((ROOT/'05_Exports/Hybrid_Projects/fe711490-61ad-4a69-b0d9-0ce6b6ce236d/project.json').read_text())
  self.temp=tempfile.TemporaryDirectory();self.store=ProjectStore(self.temp.name,ProjectData(),lambda *args:None)
  folder=self.store.folder(self.original['project_id']);(folder/'revisions').mkdir(parents=True)
  self.original.update(undo_stack=[],redo_stack=[]);self.store.write(folder/'project.json',self.original)
  self.store.write(folder/'revisions'/f"{self.original['revision']:08d}.json",dict(state=self.original['state']))
 def tearDown(self):self.temp.cleanup()
 def test_real_instances_save_restart_and_conflict(self):
  p=self.store.update(self.original['project_id'],self.original['revision'],'prepare_translation',{})
  nodes=p['state']['translation']['nodes'];self.assertGreaterEqual(len({n['source_id'] for n in nodes.values()}),2)
  edits=[]
  for i,(identity,node) in enumerate(nodes.items()):
   value=deepcopy(node);value.update(type='staircase' if i==0 else 'column');value['position']['z']=i*3;value['rotation']['y']=30
   edits.append(dict(instance_id=identity,parameters=value))
  saved=self.store.update(p['project_id'],p['revision'],'edit_translation',{'edits':edits})
  self.assertEqual(saved['state']['montage'],self.original['state']['montage'])
  self.assertEqual(saved['state']['spatial'],self.original['state']['spatial'])
  restarted=ProjectStore(self.temp.name,ProjectData(),lambda *args:None)
  self.assertEqual(restarted.read(p['project_id']),saved)
  with self.assertRaises(RevisionConflict):self.store.update(p['project_id'],p['revision'],'edit_translation',{'edits':edits})
 def test_density_and_support_edits_preserve_legacy_parameters(self):
  # 密度和局部支撑覆盖须可保存；缺省新增字段时仍保留旧变换与覆盖。
  state=deepcopy(self.original['state']);nodes=translation.prepare(state);identity=next(iter(nodes));value=deepcopy(nodes[identity]);value.update(type='staircase',density=5,supports={'landing':{'w':10},'lintel':{'enabled':False}})
  translation.edit(state,dict(instance_id=identity,parameters=value))
  saved=deepcopy(state['translation']['nodes'][identity]);self.assertEqual(saved['position'],nodes[identity]['position']);self.assertEqual(state['montage'],self.original['state']['montage'])
  legacy=deepcopy(saved);legacy.pop('density');legacy.pop('supports');translation.edit(state,dict(instance_id=identity,parameters=legacy))
  self.assertEqual(state['translation']['nodes'][identity]['density'],5);self.assertEqual(state['translation']['nodes'][identity]['supports'],saved['supports'])
  for invalid in [dict(density=6),dict(supports={'unrelated':{'w':3}}),dict(supports={'landing':{'h':-1}})]:
   with self.assertRaises(ValueError):translation.edit(state,dict(instance_id=identity,parameters={**saved,**invalid}))
 def test_invalid_dimensions_and_identity_no_write(self):
  state=deepcopy(self.original['state']);nodes=translation.prepare(state);identity=next(iter(nodes));value=deepcopy(nodes[identity]);value['dimensions']['width']=float('nan')
  with self.assertRaises(ValueError):translation.edit(state,dict(instance_id=identity,parameters=value))
  with self.assertRaises(ValueError):translation.edit(state,dict(instance_id='unrelated',parameters=value))
  self.assertEqual(translation.prepare({'montage':None}),{})
if __name__=='__main__':unittest.main()
