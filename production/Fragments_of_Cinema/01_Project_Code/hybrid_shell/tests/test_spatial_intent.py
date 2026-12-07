"""空间意图集成的聚焦事务测试；真实项目只读，模型响应仅作为明确的测试替身。"""
from pathlib import Path
from copy import deepcopy
from unittest.mock import patch
import sys,json,tempfile,unittest,uuid
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from state import ProjectStore,RevisionConflict
from spatial_intent import SpatialIntentService,canvas_identity
import spatial_intent_core as core
import canvas_state
ROOT=Path(__file__).resolve().parents[3]
SOURCE=ROOT/'05_Exports/Hybrid_Projects/b2eeb85d-33f5-4853-80e3-51bf0d5539a5/project.json'
class SpatialIntentTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.store=ProjectStore(self.tmp.name,None,lambda *a:None);self.d=json.loads(SOURCE.read_text());self.pid=str(uuid.uuid4());self.d['project_id']=self.pid
  self.d['state']['active_canvas_id']=next(c['canvas_id'] for c in self.d['state']['canvases'] if c['title']=='Space 1');canvas_state.project(self.d['state']);self.initial=deepcopy(self.d);self.store.folder(self.pid).joinpath('revisions').mkdir(parents=True);self.store.write(self.store.folder(self.pid)/'project.json',self.d);self.store.write(self.store.folder(self.pid)/'revisions'/f'{self.d["revision"]:08d}.json',{'state':self.d['state']})
  store=self.store
  class World:
   def input(_,pid,revision):return {'project_id':pid,'revision':revision,'architectural_assembly':deepcopy(store.read(pid)['state']['translation']['architectural_assembly'])}
  self.service=SpatialIntentService(self.store,World());self.store.spatial_intent=self.service
 def tearDown(self):self.tmp.cleanup()
 def generate(self):
  d=self.store.read(self.pid)
  def inference(ctx,*args,**kwargs):
   m=core.authored_constraints(ctx)
   if any(i['category']=='chair' for i in ctx['instances']):m['spatial_policy']=dict(enclosure='spacious',density='low',grouping='loose',circulation='generous',zoning='open_reception',furniture_scale='preserve',axis='central',stair_placement='central')
   return m,{'model':'unit-test-only','remaining_semantic_errors':[]}
  with patch.object(core,'interpret',side_effect=inference):return self.service.generate(dict(project_id=self.pid,canvas_id=canvas_identity(d['state'],self.pid),intent='Transaction fixture; not a model demonstration'))
 def nav(self,r):return {'valid':True,'geometry_hash':r['proposal']['assembly']['geometry_hash'],'results':[{'id':q['id'],'valid':True} for q in r['proposal']['assembly']['route_requirements']+r['proposal']['assembly']['stairs']]}
 def apply(self,r):return self.store.update(self.pid,r['revision'],'apply_spatial_intent',dict(proposal_id=r['proposal_id'],canvas_id=r['canvas_id'],navigation=self.nav(r)))
 def test_generate_discard_do_not_write(self):
  before=(self.store.folder(self.pid)/'project.json').read_bytes();r=self.generate();self.assertEqual(before,(self.store.folder(self.pid)/'project.json').read_bytes());self.assertIsInstance(r['proposal']['assembly']['openings'],dict);self.assertTrue(any(b['id'].startswith('auth:boundary:west:') for b in r['proposal']['assembly']['boxes']));self.service.discard(dict(project_id=self.pid,proposal_id=r['proposal_id']));self.assertEqual(before,(self.store.folder(self.pid)/'project.json').read_bytes())
  with self.assertRaises(ValueError):self.apply(r)
 def test_apply_reload_undo_isolation_and_connected_staleness(self):
  r=self.generate();before=deepcopy(self.d['state']);d=self.apply(r);s=d['state'];self.assertEqual(s['montage'],before['montage']);self.assertEqual(s['project_assets'],before['project_assets']);self.assertEqual(s['translation']['spatial_intent']['request_id'],r['request_id'])
  for c in s['canvases']:
   old=next(v for v in before['canvases'] if v['canvas_id']==c['canvas_id'])
   if c['canvas_id']!=r['canvas_id']:self.assertEqual(c,old)
  for k,n in before['translation']['nodes'].items():self.assertEqual(n['dimensions'],s['translation']['nodes'][k]['dimensions'])
  from connected_worlds import ConnectedWorlds
  # 只读原连接配置，替换到临时项目身份后检查摘要；不写生产连接记录。
  engine=ConnectedWorlds(self.store,Path(self.tmp.name)/'connected');status=engine.status(self.pid);changed=next(x for x in status['canvases'] if x['canvas_id']==r['canvas_id']);self.assertNotEqual(changed['geometry_hash'],before['translation']['architectural_assembly']['geometry_hash']);self.assertTrue(changed['ready'])
  self.assertEqual(self.store.read(self.pid),d);d=self.store.update(self.pid,d['revision'],'undo',{});self.assertEqual(d['state']['translation']['nodes'],before['translation']['nodes']);self.assertEqual(d['state']['montage'],before['montage'])
 def test_stale_and_failed_navigation_rejected(self):
  r=self.generate();payload=dict(proposal_id=r['proposal_id'],canvas_id=r['canvas_id'],navigation=self.nav(r));payload['navigation']['valid']=False
  with self.assertRaises(ValueError):self.store.update(self.pid,r['revision'],'apply_spatial_intent',payload)
  self.store.update(self.pid,r['revision'],'rename',{'title':'Concurrent title'})
  with self.assertRaises(RevisionConflict):self.apply(r)
 def test_all_current_canvases_use_their_own_inventory(self):
  for c in self.d['state']['canvases']:
   d=self.store.read(self.pid);d['state']['active_canvas_id']=c['canvas_id'];canvas_state.project(d['state']);self.store.write(self.store.folder(self.pid)/'project.json',d);r=self.generate();actual={f['fragment_id'] for f in c['state']['montage']['fragments'] if not f['deleted']};self.assertEqual({i['instance_id'] for i in r['context']['instances']},actual);self.assertEqual(r['canvas_id'],c['canvas_id'])
 def test_unavailable_model_preserves_manual_state(self):
  before=self.store.read(self.pid)
  with patch.object(core,'interpret',side_effect=OSError('Ollama unavailable')):
   with self.assertRaisesRegex(ValueError,'Manual generation remains available'):self.service.generate(dict(project_id=self.pid,canvas_id=canvas_identity(before['state'],self.pid),intent='Unavailable model test'))
  self.assertEqual(self.store.read(self.pid),before)
