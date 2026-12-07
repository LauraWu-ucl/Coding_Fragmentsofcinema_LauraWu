"""只检查本次共享装配、约束与持久化；不运行模型或无关全套测试。"""
from pathlib import Path
from copy import deepcopy
import json,sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).parents[1]))
import assembly,architectural_engine as engine
from state import ProjectStore,RevisionConflict
ROOT=Path(__file__).resolve().parents[3]
A='1f9181fc-46bc-4854-b6f1-17c022991003';B='61749dc8-0ce9-4144-bb36-228775dcbbd8';CROSS='fe711490-61ad-4a69-b0d9-0ce6b6ce236d';STAIR='79d03b6b-6e69-4745-a02a-bba947474ed1'
def document(id):return json.loads((ROOT/'05_Exports/Hybrid_Projects'/id/'project.json').read_text())
class EngineTests(unittest.TestCase):
 def test_both_arrangements_resolve_all_furniture_overlap(self):
  results=[]
  for id in (A,B):
   state=document(id)['state'];before=deepcopy(state['montage']);assembly.generate(state,True);a=state['translation']['architectural_assembly'];self.assertEqual(state['montage'],before);self.assertFalse(engine.validate(a)['errors']);self.assertEqual(len(a['instances']),4);self.assertEqual(a['archetype'],'kitchen');self.assertFalse(a['stairs']);self.assertFalse(any('bench' in b['id'] or 'gallery' in b['id'] for b in a['boxes']));results.append([i['node']['position'] for i in a['instances']])
  self.assertNotEqual(results[0],results[1])
 def test_belle_and_stair_organisations(self):
  state=document(CROSS)['state'];state['montage']['fragments']=[f for f in state['montage']['fragments'] if f['source_derived']['film_provenance'].get('film_title')=='BELLE DE JOUR'];assembly.generate(state,True);a=state['translation']['architectural_assembly'];self.assertEqual(a['archetype'],'domestic');self.assertFalse(a['stairs']);self.assertEqual(a['materials']['floor']['origin'],'procedural-neutral')
  state=document(STAIR)['state'];assembly.generate(state,True);a=state['translation']['architectural_assembly'];self.assertEqual(a['archetype'],'vertical');self.assertTrue(a['stairs']);self.assertGreater(a['rooms'][0]['height'],4)
 def test_manual_locks_and_conflicts_are_not_hidden(self):
  state=document(A)['state'];nodes=assembly.active_nodes(state);n=next(iter(nodes.values()));n['transform_locked']=True;n['position']={'x':0,'y':0,'z':0};saved=deepcopy(n);assembly.generate(state,True);a=state['translation']['architectural_assembly'];self.assertEqual(state['translation']['nodes'][n['instance_id']]['position'],saved['position'])
  a['instances'][1]['node']['position']=deepcopy(a['instances'][0]['node']['position']);a['instances'][1]['node']['placement_intent']='Freestanding';self.assertTrue(engine.validate(a)['errors'])
 def test_same_geometry_after_edit_and_serialization(self):
  state=document(A)['state'];assembly.generate(state,True);a=state['translation']['architectural_assembly'];n=state['translation']['nodes'][a['instances'][0]['instance_id']];n['position']['z']+=.2;engine.sync(state);self.assertEqual(a['instances'][0]['node']['position'],n['position']);self.assertEqual(engine.sync(json.loads(json.dumps(state)))['geometry_hash'],a['geometry_hash'])
 def test_revisions_restart_and_conflict_protection(self):
  doc=document(A)
  with tempfile.TemporaryDirectory() as temp:
   store=ProjectStore(temp,None,None);p=store.folder(A);(p/'revisions').mkdir(parents=True);store.write(p/'project.json',doc);saved=store.update(A,doc['revision'],'generate_assembly',{'replace_manual':True,'settings':{'archetype':'custom'}});self.assertEqual(ProjectStore(temp,None,None).read(A),saved);self.assertEqual(saved['state']['translation']['architectural_assembly']['source_revision'],saved['revision'])
   with self.assertRaises(RevisionConflict):store.update(A,doc['revision'],'generate_assembly',{'replace_manual':True})
 def test_bad_settings(self):
  for value in ({'archetype':'invented'},{'clearance':-.5},{'room_height':100}):
   with self.assertRaises(ValueError):engine.configure({},value)
if __name__=='__main__':unittest.main()
