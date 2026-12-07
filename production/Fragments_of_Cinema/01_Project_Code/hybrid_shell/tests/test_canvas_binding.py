"""真实三画布的绑定回归；所有修订写入临时目录，不修改用户项目。"""
from pathlib import Path
from copy import deepcopy
import unittest,tempfile,json,sys,uuid
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from state import ProjectStore,RevisionConflict
import canvas_state,spatial_intent_core as core
from spatial_intent import SpatialIntentService
ROOT=Path(__file__).resolve().parents[3]
SOURCE=ROOT/'05_Exports/Hybrid_Projects/b2eeb85d-33f5-4853-80e3-51bf0d5539a5/project.json'
class BindingTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.store=ProjectStore(self.tmp.name,None,lambda *a:None);self.d=json.loads(SOURCE.read_text());self.pid=str(uuid.uuid4());self.d['project_id']=self.pid;folder=self.store.folder(self.pid);(folder/'revisions').mkdir(parents=True);self.store.write(folder/'project.json',self.d);self.store.write(folder/'revisions'/f'{self.d["revision"]:08d}.json',{'state':self.d['state']})
 def tearDown(self):self.tmp.cleanup()
 def test_bound_reads_are_independent_and_order_invariant(self):
  original=deepcopy(self.d)
  for c in self.d['state']['canvases']:
   view=canvas_state.view(self.d,c['canvas_id']);self.assertEqual(view['state']['active_canvas_id'],c['canvas_id']);self.assertEqual(view['state']['montage'],c['state']['montage']);self.assertEqual(view['state']['translation'],c['state']['translation'])
   self.d['state']['canvases'].reverse();again=canvas_state.view(self.d,c['canvas_id']);self.assertEqual(again['state']['translation'],view['state']['translation']);self.d['state']['canvases'].reverse()
  self.assertEqual(self.d,original)
  with self.assertRaises(ValueError):canvas_state.view(self.d,'canvas:'+str(uuid.uuid4()))
 def test_other_canvas_cannot_receive_old_editor_save(self):
  active=canvas_state.identity(self.d['state'],self.pid);other=next(c['canvas_id'] for c in self.d['state']['canvases'] if c['canvas_id']!=active);before=self.store.read(self.pid)
  with self.assertRaises(RevisionConflict):self.store.update(self.pid,self.d['revision'],'edit_translation',{'edits':[]},canvas_id=other)
  self.assertEqual(self.store.read(self.pid),before)
 def test_switch_and_reorder_never_change_canvas_payloads(self):
  original={c['canvas_id']:deepcopy(c) for c in self.d['state']['canvases']};current=self.d
  for cid in [c['canvas_id'] for c in self.d['state']['canvases']]*2:
   current=self.store.update(self.pid,current['revision'],'switch_canvas',{'canvas_id':cid},canvas_id=canvas_state.identity(current['state'],self.pid));self.assertEqual(current['state']['montage'],original[cid]['state']['montage'])
  current=self.store.update(self.pid,current['revision'],'reorder_canvases',{'canvas_ids':list(reversed(list(original)))},canvas_id=canvas_state.identity(current['state'],self.pid));self.assertEqual({c['canvas_id']:c for c in current['state']['canvases']},original)
 def service(self):
  store=self.store
  class Worlds:
   def input(_,pid,revision):return {'project_id':pid,'revision':revision}
  return SpatialIntentService(store,Worlds())
 def test_pending_inference_cannot_cross_canvas_or_revision(self):
  cid=self.d['state']['active_canvas_id'];other=next(c['canvas_id'] for c in self.d['state']['canvases'] if c['canvas_id']!=cid)
  def delayed(ctx,*args,**kwargs):
   current=self.store.read(self.pid);self.store.update(self.pid,current['revision'],'switch_canvas',{'canvas_id':other},canvas_id=cid)
   return core.authored_constraints(ctx),{'model':'explicit test double','remaining_semantic_errors':[]}
  with patch.object(core,'interpret',side_effect=delayed):
   with self.assertRaises(RevisionConflict):self.service().generate({'project_id':self.pid,'canvas_id':cid,'revision':self.d['revision'],'intent':'Pending canvas ownership regression'})
  now=self.store.read(self.pid);self.assertEqual(now['state']['active_canvas_id'],other)
  for c in now['state']['canvases']:self.assertEqual(c,next(x for x in self.d['state']['canvases'] if x['canvas_id']==c['canvas_id']))
 def test_repeated_proposal_has_no_duplicate_enclosure_geometry(self):
  c=next(c for c in self.d['state']['canvases'] if c['title']=='Space 1');meaning=core.authored_constraints(core.context(c));meaning['spatial_policy']=dict(enclosure='retain',density='low',grouping='tight',circulation='standard',zoning='open_reception',furniture_scale='preserve',axis='central',stair_placement='central');candidate=core.proposal(c,meaning);ids=[b['id'] for b in candidate['assembly']['boxes']];self.assertEqual(len(ids),len(set(ids)))
