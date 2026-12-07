"""只核验本次语义整合：标签映射、旧编辑、真实颜色及基准兼容。"""
from pathlib import Path
from copy import deepcopy
import json,sys,unittest,importlib.util
import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).parents[1]))
import translation
from semantic_colors import palette
ROOT=Path(__file__).resolve().parents[3]

class SemanticTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.document=json.loads((ROOT/'05_Exports/Hybrid_Projects/fe711490-61ad-4a69-b0d9-0ce6b6ce236d/project.json').read_text())
  cls.fragments=[f for f in cls.document['state']['montage']['fragments'] if f['assets'].get('mask') and not f['deleted']]
 def bytes(self,f):
  return [((Path(f['assets'][role]['original_path']) if Path(f['assets'][role]['original_path']).is_absolute() else ROOT/f['assets'][role]['original_path']).read_bytes()) for role in ('source','mask','cutout')]
 def test_label_mapping_and_unsupported(self):
  expected={'Courtyard upper window':'window','Courtyard second upper window':'window','Interior wingback chair':'chair','Interior ornamental cabinet':'cabinet','Courtyard stone bollard':'bollard'}
  for f in self.fragments:self.assertEqual(translation.recommend(f),expected[f['authored']['name']])
  f=deepcopy(self.fragments[0]);f['authored'].update(name='Unidentified furniture',architectural_category='Furniture');self.assertIsNone(translation.recommend(f))
 def test_prepare_preserves_existing_numeric_edits_and_composition(self):
  state=deepcopy(self.document['state']);old=deepcopy(state['translation']['nodes']);nodes=translation.prepare(state)
  for identity,node in old.items():
   for key in ('position','rotation','dimensions','steps'):self.assertEqual(nodes[identity][key],node[key])
  self.assertEqual(state['montage'],self.document['state']['montage'])
  identities=[f['fragment_id'] for f in self.fragments if f['authored']['name']=='Courtyard upper window'];self.assertGreaterEqual(len(identities),2)
  value=deepcopy(nodes[identities[0]]);value.update(type='window',rule_mode='manual',resolution=40);value['position']['x']+=1
  untouched=deepcopy(nodes[identities[1]]);translation.edit(state,dict(instance_id=identities[0],parameters=value));self.assertEqual(nodes[identities[1]],untouched)
  with self.assertRaises(ValueError):translation.edit(state,dict(instance_id=identities[0],parameters={**value,'resolution':999}))
 def test_actual_regions_contain_exact_masked_source_pixels(self):
  for f in self.fragments:
   data=palette(*self.bytes(f),f,translation.recommend(f));original=np.array(Image.open(f['assets']['source']['original_path']).convert('RGB'));mask=np.array(Image.open(f['assets']['mask']['original_path']))
   for region in data['palettes'].values():
    for rgb,(x,y) in zip(region['rgb'],region['source_pixels']):
     self.assertGreater(mask[y,x],0);self.assertEqual(rgb,original[y,x].tolist())
 def test_chair_palette_matches_8895(self):
  spec=importlib.util.spec_from_file_location('approved_chair',ROOT/'10_Experiments/Semantic_Voxel_Chair/server.py');benchmark=importlib.util.module_from_spec(spec);spec.loader.exec_module(benchmark)
  f=next(f for f in self.fragments if f['authored']['name']=='Interior wingback chair');actual=palette(*self.bytes(f),f,'chair');self.assertEqual(actual['palettes'],benchmark.palettes()['palettes'])

if __name__=='__main__':unittest.main()
