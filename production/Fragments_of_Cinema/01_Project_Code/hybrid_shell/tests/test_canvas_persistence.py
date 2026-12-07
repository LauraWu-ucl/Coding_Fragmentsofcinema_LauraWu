"""画布迁移聚焦回归：真实旧资产只读，所有写入均使用临时项目目录。"""
from copy import deepcopy
from pathlib import Path
import hashlib,json,sys,unittest,uuid
sys.path.insert(0,str(Path(__file__).parent))
import test_state as fixtures
import canvas_state
from state import ProjectStore,RevisionConflict
from studio_sessions import StudioSessions

class CanvasPersistenceTests(unittest.TestCase):
 def setUp(self):
  fixtures.ProjectTests.setUp(self)
  original=self.store.studio_request
  def studio(path,payload):
   if path=='/api/project-fragments':return fixtures.bridge.project_fragments(payload['project_id'],payload.get('include_fullframes',False),payload.get('confirmed_fragments'))
   return original(path,payload)
  self.store.studio_request=studio
  self.update('import_montage',fixtures.bridge.legacy.generate())
 def tearDown(self):fixtures.ProjectTests.tearDown(self)
 def update(self,action,payload=None):return fixtures.ProjectTests.update(self,action,payload)
 def migrate(self):return self.update('migrate_canvases')
 def test_mixed_film_repeat_instances_connections_and_generation(self):
  self.migrate();s=self.project['state'];films={f['source_derived']['film_provenance']['film_title'] for f in s['montage']['fragments']};self.assertGreater(len(films),1)
  sessions=StudioSessions(self.store);token=sessions.open(self.project['project_id'],self.project['revision']);loaded=sessions.request(dict(token=token,operation='load'));m=loaded['montage'];f=deepcopy(next(f for f in m['fragments'] if __import__('translation').recommend(f) is not None));f['authored']['attributes']['library_fragment_id']=f['fragment_id'];f['fragment_id']='instance:'+str(uuid.uuid4());f['position']['x']+=73;f['layer_order']=len(m['fragments']);m['fragments'].append(f)
  m['schema_version']=fixtures.bridge.SCHEMA;m['connections'].append(dict(id='canvas-edge',**{'from':f['fragment_id'],'to':m['fragments'][1]['fragment_id']},kind='adjacency',enabled=True,origin='authored',attributes={}))
  self.project=sessions.request(dict(token=token,operation='save',revision=loaded['revision'],montage=m));self.project=self.store.read(self.project['project_id']);self.assertEqual(self.project['state']['montage']['connections'],m['connections'])
  self.update('prepare_translation');self.update('generate_assembly',{'replace_manual':True});a=self.project['state']['translation']['architectural_assembly'];self.assertGreater(len(a['instances']),1);self.assertIn(f['fragment_id'],[i['instance_id'] for i in a['instances']])
  self.assertEqual(self.project['state']['montage']['fragments'][-1]['assets'],f['assets'])
 def test_independent_canvases_selection_retention_and_restart(self):
  self.migrate();first=self.project['state']['active_canvas_id'];old=deepcopy(self.project['state']['canvases'][0]['state'])
  self.update('add_canvas',{'title':'Independent mixed-source space'});second=self.project['state']['active_canvas_id'];self.assertNotEqual(first,second);self.assertIsNone(self.project['state']['montage'])
  self.update('set_selection',{'selected_record_ids':self.ids,'scope':'project'});self.update('prepare_compose');m=deepcopy(self.project['state']['montage']);m['fragments'][0]['position']['x']+=99;self.update('import_montage',m)
  self.update('set_selection',{'selected_record_ids':[],'scope':'project'});self.assertEqual(self.project['state']['selection'],[]);self.assertTrue(self.project['state']['project_assets']['sources']);self.assertEqual(self.project['state']['montage'],m)
  self.update('switch_canvas',{'canvas_id':first});self.assertEqual(canvas_state.local(self.project['state']),old)
  restored=ProjectStore(self.folder.name,self.data,fixtures.studio_request).read(self.project['project_id']);self.assertEqual(restored,self.project)
  self.assertEqual(len(restored['state']['canvases']),2);self.assertEqual(restored['state']['active_world_id'],first)
 def test_new_discover_sources_only_update_library_on_existing_canvas(self):
  self.migrate();before=deepcopy(self.project['state']['montage'])
  self.update('set_selection',{'selected_record_ids':self.ids,'scope':'project'});self.update('prepare_compose')
  self.assertEqual(self.project['state']['montage'],before)
  self.assertEqual(self.project['state']['selection'],self.ids)
 def test_json_round_trip_preserves_canvas_ids_and_evidence(self):
  self.migrate();self.update('prepare_translation');self.update('generate_assembly',{'replace_manual':True});self.update('add_canvas',{'title':'Second canvas'})
  restored=self.store.import_state(json.loads(json.dumps(self.project)));self.assertEqual(restored['project_assets'],self.project['state']['project_assets'])
  self.assertEqual([c['canvas_id'] for c in restored['canvases']],[c['canvas_id'] for c in self.project['state']['canvases']])
  destination=self.store.create('JSON import destination');saved=self.store.update(destination['project_id'],0,'import_project',json.loads(json.dumps(self.project)))
  self.assertEqual(self.store.read(destination['project_id']),saved)
  self.assertEqual(saved['state']['project_assets'],restored['project_assets'])
  for original,checked in zip(self.project['state']['canvases'],restored['canvases']):
   self.assertEqual(checked['state'].get('montage'),original['state'].get('montage'));self.assertEqual(checked['state'].get('translation'),original['state'].get('translation'))
 def test_real_multi_world_migration_preserves_saved_assemblies_and_sam(self):
  root=Path(__file__).resolve().parents[3];old=json.loads((root/'05_Exports/Hybrid_Projects/60bdd293-e99c-4ccb-a3de-b94e2749186e/project.json').read_text())['state'];s=deepcopy(old);canvas_state.migrate(s)
  self.assertEqual(len(s['canvases']),len(old['film_worlds']));self.assertEqual(len(s['project_assets']['fragments']),sum(len(w['state']['extraction']['fragments']) for w in old['film_worlds']))
  for c,w in zip(s['canvases'],old['film_worlds']):self.assertEqual(c['canvas_id'],w['world_id']);self.assertEqual(c['state'],canvas_state.local(w['state']))
  from sam_extraction import ExtractionService
  self.store.extraction=ExtractionService(self.data,root/'04_Model_Assets/Panoramas_400/SAM_Extraction');doc={**self.project,'state':s};restored=self.store.import_state(json.loads(json.dumps(doc)))
  self.assertEqual(restored['project_assets']['fragments'],s['project_assets']['fragments']);self.assertEqual(restored['project_assets']['selection'],s['project_assets']['selection'])
  for a,b in zip(s['canvases'],restored['canvases']):
   self.assertEqual(a['state'].get('translation',{}).get('architectural_assembly'),b['state'].get('translation',{}).get('architectural_assembly'))
 def test_migration_is_explicit_reversible_and_old_revisions_unchanged(self):
  before=deepcopy(self.project);folder=self.store.folder(before['project_id']);hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (folder/'revisions').glob('*.json')};self.assertNotIn('canvas_schema',self.store.read(before['project_id'])['state'])
  self.migrate();self.assertEqual(self.project['state']['montage'],before['state']['montage']);self.update('undo');self.assertEqual(self.project['state'],before['state'])
  for name,digest in hashes.items():self.assertEqual(hashlib.sha256((folder/'revisions'/name).read_bytes()).hexdigest(),digest)
  self.update('redo');self.assertTrue(canvas_state.enabled(self.project['state']))
 def test_fresh_model_does_not_make_canvases_from_film_identity(self):
  doc=self.store.create('Fresh canvas model',multi_film=True,canvas_model=True);self.project=doc
  self.update('set_selection',{'selected_record_ids':self.ids,'scope':'project'});s=self.project['state'];self.assertEqual(len(s['canvases']),1);self.assertEqual(s['selection'],self.ids)
  self.assertGreater(len({s['scenes'][i]['metadata']['film_id'] for i in self.ids}),1)
  import film_worlds
  plan=film_worlds.selection_plan(s,self.store);self.assertEqual(plan['mode'],'canvas');self.assertEqual(plan['selected_count'],len(self.ids))
  self.update('complete_stage',{'target':'extract','world_id':s['active_world_id'],'assignment':{'signature':plan['signature'],'activate_world_id':plan['activate_world_id']}})
  self.assertEqual(self.project['state']['selection'],self.ids)
 def test_geometry_locks_and_transforms_survive_migration_and_undo(self):
  self.update('prepare_translation');node=next(n for n in self.project['state']['translation']['nodes'].values() if n['type'])
  value=deepcopy(node);value['transform_locked']=True;value['manual_transform']=True;value['rotation']['y']=30
  self.update('edit_translation',{'instance_id':node['instance_id'],'parameters':value});self.update('generate_assembly',{'replace_manual':True});before=deepcopy(self.project['state'])
  self.migrate();self.assertEqual(self.project['state']['translation'],before['translation']);self.update('undo');self.assertEqual(self.project['state'],before)
 def test_canvas_session_and_revision_protection(self):
  sessions=StudioSessions(self.store);old=sessions.open(self.project['project_id'],self.project['revision']);self.migrate()
  with self.assertRaises(RevisionConflict):sessions.request(dict(token=old,operation='load'))
  token=sessions.open(self.project['project_id'],self.project['revision']);loaded=sessions.request(dict(token=token,operation='load'));self.update('rename',{'title':'Newer edit'})
  with self.assertRaises(RevisionConflict):sessions.request(dict(token=token,operation='save',revision=loaded['revision'],montage=loaded['montage']))
  self.update('add_canvas',{'title':'Other space'})
  with self.assertRaises(RevisionConflict):sessions.request(dict(token=token,operation='save',revision=self.project['revision'],montage=loaded['montage']))
 def test_conflicts_unowned_masks_and_bad_canvas_ids_are_rejected(self):
  self.migrate();m=deepcopy(self.project['state']['montage']);m['fragments'][0]['assets']['mask']['sha256']='0'*64
  with self.assertRaises(ValueError):self.update('import_montage',m)
  before=deepcopy(self.project)
  with self.assertRaises(ValueError):self.update('switch_canvas',{'canvas_id':'../../outside'})
  self.assertEqual(self.store.read(before['project_id']),before)
  bad=deepcopy(self.project);bad['state']['canvases'].append(deepcopy(bad['state']['canvases'][0]))
  with self.assertRaises(ValueError):self.store.import_state(bad)
  # 实际冲突测试以两个保留来源目录中的同 ID 不同内容为准。
  target={};canvas_state.merge_records(target,{'x':{'source_id':'one'}},'fragment')
  with self.assertRaises(ValueError):canvas_state.merge_records(target,{'x':{'source_id':'two'}},'fragment')
if __name__=='__main__':unittest.main()
