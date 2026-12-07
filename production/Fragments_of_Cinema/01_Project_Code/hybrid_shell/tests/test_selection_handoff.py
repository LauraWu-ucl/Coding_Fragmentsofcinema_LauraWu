"""选择归属交接只修改选择和活动世界，保护旧编辑与原子修订。"""
from test_film_worlds import *
import workflow
class SelectionHandoffTests(unittest.TestCase):
 def test_fresh_confirm_and_persistence(self):
  with tempfile.TemporaryDirectory() as folder:
   store=ProjectStore(folder,Data(),None);doc=store.create(multi_film=True)
   doc=store.update(doc['project_id'],0,'set_selection',{'selected_record_ids':['1','2'],'scope':'project'})
   plan=film_worlds.selection_plan(doc['state'],store);target=plan['groups'][1]['world_id']
   doc=store.update(doc['project_id'],doc['revision'],'complete_stage',{'target':'extract','world_id':doc['state']['active_world_id'],'assignment':{'signature':plan['signature'],'activate_world_id':target}})
   self.assertEqual(doc['state']['selection'],['2']);self.assertEqual(ProjectStore(folder,Data(),None).read(doc['project_id']),doc)
 def test_replaced_selection_preserves_authored_world(self):
  with tempfile.TemporaryDirectory() as folder:
   store=ProjectStore(folder,Data(),None);s=store.empty_state('retained');s.update(film_worlds=[],active_world_id=None)
   film_worlds.selection(s,['0'],store,True);s['translation']={'nodes':{},'architectural_assembly':{'authored':'unchanged','locked':True}};film_worlds.commit(s);old=deepcopy(s['film_worlds'][0]['state'])
   film_worlds.selection(s,[],store,True);film_worlds.selection(s,['3','4','5'],store,True);self.assertEqual(s['selection'],[])
   plan=film_worlds.selection_plan(s,store);self.assertEqual(plan['selected_count'],3);self.assertEqual(plan['retained_worlds'],['0'])
   film_worlds.confirm_selection(s,store,dict(signature=plan['signature'],activate_world_id=plan['activate_world_id']))
   self.assertEqual(s['selection'],['3']);old['selection']=[];self.assertEqual(s['film_worlds'][0]['state'],old)
 def test_stale_or_unselected_world_rejected(self):
  with tempfile.TemporaryDirectory() as folder:
   store=ProjectStore(folder,Data(),None);s=store.empty_state('test');s.update(film_worlds=[],active_world_id=None);film_worlds.selection(s,['0'],store,True);plan=film_worlds.selection_plan(s,store)
   film_worlds.selection(s,['1'],store,True);before=deepcopy(s)
   with self.assertRaisesRegex(ValueError,'changed'):film_worlds.confirm_selection(s,store,dict(signature=plan['signature'],activate_world_id=plan['activate_world_id']))
   self.assertEqual(s,before)
 def test_legacy_single_film_keeps_geometry(self):
  with tempfile.TemporaryDirectory() as folder:
   store=ProjectStore(folder,Data(),None);s=store.empty_state('legacy');store.add_scene(s,'0');s['selection']=['0'];plan=film_worlds.selection_plan(s,store)
   film_worlds.confirm_selection(s,store,dict(signature=plan['signature'],activate_world_id=plan['activate_world_id']));self.assertEqual(s['selection'],['0']);self.assertEqual(len(s['film_worlds']),1)
