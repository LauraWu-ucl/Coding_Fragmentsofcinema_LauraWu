"""电影分区只测试真实来源、独立编辑和修订，不重复模型推理。"""
from pathlib import Path
from copy import deepcopy
import json,sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).parents[1]))
import film_worlds
from state import ProjectStore,RevisionConflict
from studio_sessions import StudioSessions
ROOT=Path(__file__).resolve().parents[3]
class Data:
 records={str(i):{} for i in range(6)}
 def record(self,id,verify_hash=False):return dict(scene_id=id,metadata=dict(film_id='film-'+id,film_title=id),media={})
class WorldsTests(unittest.TestCase):
 def test_additional_films_and_independent_state(self):
  with tempfile.TemporaryDirectory() as d:
   store=ProjectStore(d,Data(),lambda p,v:v);doc=store.create(multi_film=True);id=doc['project_id']
   doc=store.update(id,0,'set_selection',{'selected_record_ids':['0','1','2']});s=doc['state'];self.assertEqual(len(s['film_worlds']),3);self.assertEqual(s['selection'],['0']);first=s['active_world_id'];second=s['film_worlds'][1]['world_id']
   s['translation']={'nodes':{},'marker':'first'};film_worlds.commit(s);store.write(store.folder(id)/'project.json',doc)
   doc=store.update(id,1,'switch_world',{'world_id':second});self.assertNotIn('translation',doc['state']);doc=store.update(id,2,'set_selection',{'selected_record_ids':[]});self.assertEqual(doc['state']['selection'],[])
   doc=store.update(id,3,'switch_world',{'world_id':first});self.assertEqual(doc['state']['selection'],['0']);self.assertEqual(doc['state']['translation']['marker'],'first')
   doc=store.update(id,4,'set_selection',{'selected_record_ids':['0','3']});self.assertEqual(len(doc['state']['film_worlds']),4);self.assertEqual(doc['state']['translation']['marker'],'first');self.assertTrue(all('translation' not in w['state'] for w in doc['state']['film_worlds'][1:]))
 def test_add_empty_remove_confirmation_and_undo(self):
  with tempfile.TemporaryDirectory() as d:
   store=ProjectStore(d,Data(),lambda p,v:v);doc=store.create(multi_film=True);pid=doc['project_id']
   for i in range(5):doc=store.update(pid,doc['revision'],'add_world',{'source_id':str(i)})
   self.assertEqual(len(doc['state']['film_worlds']),5);self.assertTrue(all(w['state']['montage'] is None for w in doc['state']['film_worlds']));wid=doc['state']['active_world_id'];before=deepcopy(doc['state']['film_worlds'])
   with self.assertRaises(ValueError):store.update(pid,doc['revision'],'remove_world',{'world_id':wid})
   doc=store.update(pid,doc['revision'],'remove_world',{'world_id':wid,'confirm_world_id':wid});self.assertEqual(len(doc['state']['film_worlds']),4);self.assertNotEqual(doc['state']['active_world_id'],wid)
   doc=store.update(pid,doc['revision'],'undo',{});self.assertEqual(doc['state']['film_worlds'],before)
 def test_global_selection_does_not_erase_other_world_editing(self):
  with tempfile.TemporaryDirectory() as d:
   store=ProjectStore(d,Data(),None);s=store.empty_state('test');s.update(film_worlds=[],active_world_id=None);film_worlds.selection(s,['0','1','2','3'],store,True);s['montage']=None;film_worlds.commit(s)
   film_worlds.switch(s,s['film_worlds'][1]['world_id']);film_worlds.selection(s,['0','2','3'],store,True);self.assertEqual([w['state']['selection'] for w in s['film_worlds']],[['0'],[],['2'],['3']])
 def test_order_ports_and_undo_survive_restart(self):
  with tempfile.TemporaryDirectory() as d:
   store=ProjectStore(d,Data(),lambda p,v:v);doc=store.create(multi_film=True);pid=doc['project_id'];doc=store.update(pid,0,'set_selection',{'selected_record_ids':['0','1','2']});ids=[w['world_id'] for w in doc['state']['film_worlds']]
   doc=store.update(pid,1,'reorder_worlds',{'world_ids':list(reversed(ids))});self.assertEqual([w['world_id'] for w in doc['state']['film_worlds']],list(reversed(ids)));self.assertEqual(doc['state']['world_transitions'][0]['destination_material_world'],ids[1]);self.assertEqual(doc['state']['world_transitions'][1]['destination_material_world'],ids[0]);self.assertIsNone(doc['state']['world_transitions'][0]['entry'])
   doc=store.update(pid,2,'undo',{});self.assertEqual([w['world_id'] for w in doc['state']['film_worlds']],ids);self.assertEqual(ProjectStore(d,Data(),None).read(pid),doc)
 def test_stale_studio_token_cannot_load_other_film(self):
  with tempfile.TemporaryDirectory() as d:
   store=ProjectStore(d,Data(),lambda p,v:v);doc=store.create(multi_film=True);doc=store.update(doc['project_id'],0,'set_selection',{'selected_record_ids':['0','1']});sessions=StudioSessions(store);sessions.sessions['token']={'project_id':doc['project_id'],'world_id':doc['state']['active_world_id'],'expires':10**12};store.update(doc['project_id'],1,'switch_world',{'world_id':doc['state']['film_worlds'][1]['world_id']})
   with self.assertRaises(RevisionConflict):sessions.request({'token':'token','operation':'load'})
 def test_legacy_read_and_switch_validation(self):
  state=ProjectStore.__new__(ProjectStore).empty_state('old');old=deepcopy(state);film_worlds.commit(state);self.assertEqual(old,state)
  with self.assertRaises(ValueError):film_worlds.switch(state,'../../bad')
 def test_reviewed_single_film_keeps_exact_assembly(self):
  for id in ['f23d1c31-1f70-4fb7-b178-50db16ec278a','5249f6dd-3d5a-4581-aa65-3984f02b1307']:
   s=json.loads((ROOT/'05_Exports/Hybrid_Projects'/id/'project.json').read_text())['state'];a=deepcopy(s['translation']['architectural_assembly']);film_worlds.enable(s);self.assertEqual(s['translation']['architectural_assembly'],a)
 def test_cross_world_leak_is_rejected(self):
  store=ProjectStore.__new__(ProjectStore);store.data=Data();s=store.empty_state('test');s.update(film_worlds=[],active_world_id=None);film_worlds.selection(s,['0','1'],store);s['selection'].append('1')
  with self.assertRaises(ValueError):film_worlds.commit(s)
if __name__=='__main__':unittest.main()
