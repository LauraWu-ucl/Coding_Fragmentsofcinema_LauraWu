"""仅验证排列、外部变换、独立配置和陈旧引用；不运行整个生产测试套件。"""
from pathlib import Path
from copy import deepcopy
import json,tempfile,unittest
from assembly_config import plan,intersects,ConfigStore
HERE=Path(__file__).parent;ROOT=HERE.parents[1]
class AssemblyTests(unittest.TestCase):
 def setUp(self):
  fixture=json.loads((HERE/'test-project.json').read_text());self.document=json.loads((ROOT/'05_Exports/Hybrid_Projects'/fixture['project_id']/'project.json').read_text());self.before=deepcopy(self.document)
  self.entries=[]
  for c in self.document['state']['canvases']:
   a=c['state']['translation']['architectural_assembly'];r=a['rooms'][0]
   self.entries.append(dict(canvas_id=c['canvas_id'],geometry_hash=a['geometry_hash'],rotation_y=0,bounds=dict(min=[r['cx']-r['w']/2,0,r['cz']-r['d']/2],max=[r['cx']+r['w']/2,r['height'],r['cz']+r['d']/2])))
 def test_varying_dimensions_order_rotation_and_no_source_changes(self):
  gap=max(c['state']['translation']['architectural_assembly']['parameters']['clearance'] for c in self.document['state']['canvases']);a=plan(self.document,self.entries,gap)
  self.entries.reverse();self.entries[0]['rotation_y']=90;b=plan(self.document,self.entries,gap)
  self.assertNotEqual([s['canvas_id'] for s in a['spaces']],[s['canvas_id'] for s in b['spaces']]);self.assertNotEqual(a['spaces'][0]['world_transform'],b['spaces'][0]['world_transform'])
  for i,x in enumerate(b['spaces']):
   for y in b['spaces'][:i]:self.assertFalse(intersects(x['world_bounds'],y['world_bounds']))
  self.assertEqual(self.document,self.before);self.assertEqual(len(b['connections']),2);self.assertTrue(all(not c['traversable'] for c in b['connections']))
 def test_stale_and_duplicate_sources_rejected(self):
  self.entries[0]['geometry_hash']='outdated'
  with self.assertRaises(ValueError):plan(self.document,self.entries,1)
  self.entries[0]=self.entries[1]
  with self.assertRaises(ValueError):plan(self.document,self.entries,1)
 def test_save_reload_and_revision_conflict(self):
  a=plan(self.document,self.entries,1)
  with tempfile.TemporaryDirectory() as folder:
   store=ConfigStore(folder);saved=store.save(a);self.assertEqual(json.loads(store.path(saved['configuration_id']).read_text()),saved)
   store.save(a,saved['configuration_id'],0)
   with self.assertRaises(ValueError):store.save(a,saved['configuration_id'],0)
   with self.assertRaises(ValueError):store.path('../../outside')
if __name__=='__main__':unittest.main()
