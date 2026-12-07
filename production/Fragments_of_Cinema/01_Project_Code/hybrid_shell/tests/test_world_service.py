"""只验证世界输入适配、身份、只读性和错误边界，不运行 ML 或全套回归。"""
from pathlib import Path
from copy import deepcopy
import json,sys,uuid,unittest
sys.path.insert(0,str(Path(__file__).parents[1]))
from world_service import WorldService
from state import RevisionConflict
ROOT=Path(__file__).resolve().parents[3]
class MemoryStore:
 def __init__(self,document):self.document=document
 def read(self,identity):
  if str(uuid.UUID(identity))!=identity or identity!=self.document['project_id']:raise ValueError('Invalid project ID')
  return deepcopy(self.document)
class WorldServiceTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.path=ROOT/'05_Exports/Hybrid_Projects/fe711490-61ad-4a69-b0d9-0ce6b6ce236d/project.json';cls.raw=cls.path.read_bytes();cls.document=json.loads(cls.raw);cls.service=WorldService(MemoryStore(cls.document));cls.value=cls.service.input(cls.document['project_id'],cls.document['revision'])
 def test_actual_ids_and_original_transforms(self):
  value=self.value;state=self.document['state'];expected={f['fragment_id'] for f in state['montage']['fragments'] if not f['deleted'] and f['assets'].get('mask') and state['translation']['nodes'][f['fragment_id']]['type']}
  self.assertEqual({i['instance_id'] for i in value['instances']},expected);self.assertEqual(value['world'],self.document['project_id']);self.assertEqual(len(value['instances']),6)
  for n in value['instances']:self.assertEqual(n['translate'],state['translation']['nodes'][n['instance_id']])
  windows=[i for i in value['instances'] if i['type']=='window'];self.assertEqual(len(windows),3);self.assertEqual(len({i['instance_id'] for i in windows}),3)
 def test_cache_readonly_and_source_urls(self):
  self.assertEqual(self.service.input(self.document['project_id']),self.value);self.assertEqual(self.path.read_bytes(),self.raw)
  for a in self.value['assets'].values():
   for role,url in a['urls'].items():self.assertTrue(url.startswith('/world/media/'));self.assertEqual(url.rsplit('/',1)[1],a['hashes'][role]);self.assertTrue(self.service.binary(url)[0])
 def test_invalid_identity_revision_and_paths(self):
  with self.assertRaises(ValueError):self.service.input('../../project')
  with self.assertRaises(RevisionConflict):self.service.input(self.document['project_id'],self.document['revision']-1)
  with self.assertRaises(ValueError):self.service.binary('/world/media/../../server.py')
  self.assertIsNone(self.service.static('/world/../../server.py'))
 def test_no_demo_substitution_or_bad_mask(self):
  d=deepcopy(self.document);d['state']['montage']['fragments']=[]
  with self.assertRaisesRegex(ValueError,'No demo assets'):WorldService(MemoryStore(d)).input(d['project_id'])
  d=deepcopy(self.document);f=next(f for f in d['state']['montage']['fragments'] if not f['deleted'] and f['assets'].get('mask'));f['assets']['mask']['sha256']='0'*64
  with self.assertRaisesRegex(ValueError,'Verified asset changed'):WorldService(MemoryStore(d)).input(d['project_id'])
if __name__=='__main__':unittest.main()
