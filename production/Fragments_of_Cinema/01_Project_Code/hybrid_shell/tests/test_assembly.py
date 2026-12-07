"""只测试空间组装、真实跨影片重复实例及楼梯落台，不写入正式项目。"""
from copy import deepcopy
import json,sys,unittest,tempfile,math
from pathlib import Path
sys.path[:0]=[str(Path(__file__).parents[1]),str(Path(__file__).parents[2])]
import assembly,translation
from state import ProjectStore,RevisionConflict
from project_data import ProjectData
ROOT=Path(__file__).resolve().parents[3]
PROJECT='fe711490-61ad-4a69-b0d9-0ce6b6ce236d'
class AssemblyTests(unittest.TestCase):
 def setUp(self):
  self.original=json.loads((ROOT/'05_Exports/Hybrid_Projects'/PROJECT/'project.json').read_text());self.state=deepcopy(self.original['state'])
 def test_mapping_repeated_windows_and_explicit_regeneration(self):
  before=deepcopy(self.state['montage']);original=deepcopy(translation.prepare(self.state));translation.prepare(self.state);self.assertEqual(original,self.state['translation']['nodes'])
  with self.assertRaises(ValueError):assembly.generate(self.state)
  assembly.generate(self.state,True);result=deepcopy(self.state['translation']);assembly.generate(self.state,True);self.assertEqual(result,self.state['translation']);self.assertEqual(before,self.state['montage'])
  windows=[n for n in assembly.active_nodes(self.state).values() if n['type']=='window'];self.assertEqual(len(windows),3);self.assertEqual(len({n['instance_id'] for n in windows}),3)
  f=next(f for f in self.state['montage']['fragments'] if f['fragment_id']==windows[0]['instance_id']);f['position']['x']+=160
  assembly.generate(self.state,True);self.assertNotEqual(result['nodes'][f['fragment_id']]['position'],self.state['translation']['nodes'][f['fragment_id']]['position'])
  n=self.state['translation']['nodes'][f['fragment_id']];n['position']['x']+=.17;translation.prepare(self.state);self.assertEqual(n['position']['x'],self.state['translation']['nodes'][f['fragment_id']]['position']['x'])
 def test_wall_openings_support_and_removal(self):
  assembly.generate(self.state,True);a=assembly.ensure(self.state);evaluation=assembly.evaluate(self.state)
  self.assertFalse(evaluation['warnings']);self.assertEqual(sum(map(len,evaluation['openings'].values())),3)
  self.assertEqual(len(a['supports']),2);self.assertEqual(len(a['relationships']),6)
  a['supports']['auth:wall:montage:0']['removed']=True;assembly.apply(self.state,a);self.assertTrue(assembly.evaluate(self.state)['warnings'])
 def test_approved_stair_landing_no_duplicate_and_alignment(self):
  # 读取已审核的真实 Overlook 楼梯项目，只在内存中测试落台连接。
  self.state=json.loads((ROOT/'05_Exports/Hybrid_Projects/79d03b6b-6e69-4745-a02a-bba947474ed1/project.json').read_text())['state'];self.state['translation'].pop('assembly',None)
  identity=next(iter(assembly.active_nodes(self.state)));n=self.state['translation']['nodes'][identity];n.update(type='staircase',rule_mode='manual',position=dict(x=2,y=0,z=3),rotation=dict(x=0,y=30,z=0),dimensions=dict(width=3,height=3,depth=6),supports={})
  a=assembly.ensure(self.state);sid=assembly.add_landing(self.state,identity);self.assertEqual(sid,assembly.add_landing(self.state,identity));e=assembly.evaluate(self.state)
  self.assertEqual(e['suppressed'][identity],['landing']);self.assertEqual(len(a['supports']),1);self.assertEqual(list(e['statuses'].values()),['Valid'])
  a['supports'][sid]['dimensions']['depth']=8;rid=next(iter(a['relationships']));assembly.align(self.state,rid);self.assertEqual(assembly.evaluate(self.state)['statuses'][rid],'Valid')
  a['supports'][sid]['removed']=True;self.assertEqual(assembly.evaluate(self.state)['suppressed'][identity],['landing'])
 def test_passage_trim_block_and_invalid_levels(self):
  self.state['montage']['fragments']=[];self.state['translation']={'nodes':{}};a=assembly.ensure(self.state)
  for key,x in [('a',0),('b',8)]:a['supports']['auth:'+key]=assembly.support('auth:'+key,'floor',key,assembly.pos(x,-.15,0),assembly.dims(4,.3,4))
  r=dict(id='rel:link',kind='passage',**{'from':'auth:a','to':'auth:b'},enabled=True,parameters=dict(width=1.4,headroom=2.3),origin='authored')
  assembly.add_relation(self.state,{'relationship':r});e=assembly.evaluate(self.state);self.assertEqual(len(e['derived_supports']),1);self.assertAlmostEqual(e['derived_supports'][0]['dimensions']['depth'],4)
  # 在桥中放入真实项目的柜子实例，阻挡时不能仍宣称连接有效。
  f=deepcopy(next(f for f in self.original['state']['montage']['fragments'] if f['fragment_id'].startswith('sam:') and not f['deleted']))
  self.state['montage']['fragments']=[f];n=next(iter(assembly.active_nodes(self.state).values()));n['position']=assembly.pos(4,0,0);n['dimensions']=assembly.dims(1,2,1)
  self.assertFalse(assembly.evaluate(self.state)['derived_supports']);self.assertIn('intersects',assembly.evaluate(self.state)['statuses']['rel:link'])
  self.state['montage']['fragments']=[]
  assembly.ensure(self.state)['supports']['auth:b']['position']['y']=2;self.assertFalse(assembly.evaluate(self.state)['derived_supports']);self.assertIn('levels differ',assembly.evaluate(self.state)['statuses']['rel:link'])
 def test_atomic_save_restart_conflict_and_bad_ids(self):
  with tempfile.TemporaryDirectory() as temp:
   store=ProjectStore(temp,ProjectData(),lambda *args:None);folder=store.folder(PROJECT);(folder/'revisions').mkdir(parents=True);store.write(folder/'project.json',self.original)
   saved=store.update(PROJECT,self.original['revision'],'generate_assembly',{'replace_manual':True});self.assertEqual(saved['state']['montage'],self.original['state']['montage']);self.assertEqual(ProjectStore(temp,ProjectData(),lambda *a:None).read(PROJECT),saved)
   support=saved['state']['translation']['assembly']['supports']['auth:floor:montage'];support['dimensions']['width']+=1
   edited=store.update(PROJECT,saved['revision'],'edit_translation',{'edits':[],'assembly':saved['state']['translation']['assembly']})
   self.assertEqual(edited['state']['translation']['assembly']['supports']['auth:floor:montage']['dimensions']['width'],support['dimensions']['width'])
   self.assertEqual(edited['state']['montage'],self.original['state']['montage'])
   with self.assertRaises(RevisionConflict):store.update(PROJECT,self.original['revision'],'generate_assembly',{'replace_manual':True})
   a=deepcopy(saved['state']['translation']['assembly']);a['supports']['../../bad']={}
   with self.assertRaises(ValueError):assembly.apply(saved['state'],a)
if __name__=='__main__':unittest.main()
