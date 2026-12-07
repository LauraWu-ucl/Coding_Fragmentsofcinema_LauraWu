"""只验证 B1 独立保存、安全引用和源数据不可变；不运行生产测试套件。"""
from pathlib import Path
from copy import deepcopy
import json,tempfile,unittest
from corridor_store import CorridorStore
HERE=Path(__file__).parent;ROOT=HERE.parents[1]
class CorridorTests(unittest.TestCase):
 def setUp(self):
  folder=ROOT/'05_Exports/Multi_Space_Assemblies';self.layer=json.loads(max((folder/'connections').glob('*.json'),key=lambda p:p.stat().st_mtime).read_text());self.config=json.loads((folder/(self.layer['configuration_id']+'.json')).read_text());self.doc=json.loads((ROOT/'05_Exports/Hybrid_Projects'/self.config['project_id']/'project.json').read_text())
 def test_save_reload_without_touching_sources(self):
  before=deepcopy(self.doc)
  with tempfile.TemporaryDirectory() as folder:
   store=CorridorStore(folder);value=store.save(self.layer,self.config,self.doc);self.assertEqual(store.read(value['connection_layer_id']),value);self.assertEqual(self.doc,before);self.assertFalse(value['player_traversal_implemented'])
 def test_stale_reference_and_failed_clearance_rejected(self):
  with tempfile.TemporaryDirectory() as folder:
   store=CorridorStore(folder);bad=deepcopy(self.layer);bad['configuration_revision']+=1
   with self.assertRaises(ValueError):store.save(bad,self.config,self.doc)
   bad=deepcopy(self.layer);bad['validation'][0]['valid']=False
   with self.assertRaises(ValueError):store.save(bad,self.config,self.doc)
 def test_only_enclosure_opening_adjustments_allowed(self):
  with tempfile.TemporaryDirectory() as folder:
   store=CorridorStore(folder);bad=deepcopy(self.layer);bad['opening_adjustments'][0]['suppressed_box_ids']=['auth:floor']
   with self.assertRaises(ValueError):store.save(bad,self.config,self.doc)
   with self.assertRaises(ValueError):store.read('../../outside')
if __name__=='__main__':unittest.main()
