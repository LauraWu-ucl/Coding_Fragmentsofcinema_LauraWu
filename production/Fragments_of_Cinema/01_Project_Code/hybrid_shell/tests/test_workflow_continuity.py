"""只验证阶段交接与真实项目实例覆盖，不触发模型或改写用户项目。"""
import sys,json,unittest,tempfile
from pathlib import Path
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).parents[1]))
import workflow,translation
from state import ProjectStore
ROOT=Path(__file__).parents[3];PID='e1102141-a623-43e5-881a-be0f05105a43'
# 固定真实断点快照，后续用户编辑不会让回归测试无故改变。
def document():return json.loads((Path(__file__).parent/'fixtures/continuity-stale.json').read_text())
def state():return document()['state']
class ContinuityTests(unittest.TestCase):
 def test_actual_report_identifies_saved_four_layers_and_stale_assembly(self):
  s=state();r=workflow.assessment(s);self.assertEqual(r['active_instances'],4);self.assertEqual(len(r['supported']),2);self.assertEqual({i['name'] for i in r['unresolved']},{'desk','lamp'});self.assertTrue(r['needs_update']);self.assertEqual(len(r['missing']),2)
 def test_existing_architecture_requires_confirmation_then_covers_all_supported(self):
  s=state();before=deepcopy(s)
  with self.assertRaises(ValueError):workflow.complete(None,s,'translate')
  self.assertEqual(before['translation']['architectural_assembly'],s['translation']['architectural_assembly']);workflow.complete(None,s,'translate',True);r=workflow.require_saved_assembly(s);self.assertFalse(r['missing']);self.assertFalse(r['extra']);self.assertEqual(len([i for i in s['translation']['architectural_assembly']['instances'] if i['active']]),2)
 def test_lock_and_montage_survive_explicit_generation(self):
  s=state();translation.prepare(s);fid=workflow.assessment(s)['supported'][0];n=s['translation']['nodes'][fid];n['transform_locked']=True;n['position']={'x':-.5,'y':0,'z':-.5};old=deepcopy(n);m=deepcopy(s['montage']);workflow.complete(None,s,'translate',True);self.assertEqual(s['translation']['nodes'][fid]['position'],old['position']);self.assertEqual(s['montage'],m)
 def test_block_early_explore_and_wrong_world(self):
  s=state()
  with self.assertRaises(ValueError):workflow.require_saved_assembly(s)
  d=document()
  with tempfile.TemporaryDirectory() as temp:
   store=ProjectStore(temp,None,None);folder=store.folder(PID);(folder/'revisions').mkdir(parents=True);store.write(folder/'project.json',d)
   with self.assertRaises(ValueError):store.update(PID,d['revision'],'complete_stage',{'target':'explore','world_id':'wrong'})
   self.assertEqual(store.read(PID),d)
 def test_missing_current_world_frames_is_actionable(self):
  s=state();s['selection']=[]
  with self.assertRaisesRegex(ValueError,'world'):workflow.complete(None,s,'extract')
if __name__=='__main__':unittest.main()
