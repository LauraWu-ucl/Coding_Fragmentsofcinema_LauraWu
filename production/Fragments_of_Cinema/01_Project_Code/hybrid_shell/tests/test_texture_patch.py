"""核对审核楼梯的原型贴片像素，并验证通用 SAM 贴片没有透明背景。"""
from pathlib import Path
from io import BytesIO
import json,sys,unittest
import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).parents[1]))
from texture_patch import patch
ROOT=Path(__file__).resolve().parents[3]
WORLD=Path(json.loads((ROOT/'project_config.json').read_text())['prototypes']['single_world'])/'dist/assets'
class PatchTests(unittest.TestCase):
 def test_reviewed_patch_matches_original_pixels(self):
  ref=json.loads((WORLD/'source.json').read_text())
  result=Image.open(BytesIO(patch((WORLD/'source-still.jpg').read_bytes(),(WORLD/'reviewed-mask.png').read_bytes(),ref['texture_crop'])))
  expected=Image.open(WORLD/'tread-texture.png')
  self.assertEqual(result.mode,'RGB');self.assertEqual(result.size,(16,32))
  self.assertTrue(np.array_equal(np.asarray(result),np.asarray(expected)))
 def test_current_project_masks_use_interior_patch(self):
  project=json.loads((ROOT/'05_Exports/Hybrid_Projects/fe711490-61ad-4a69-b0d9-0ce6b6ce236d/project.json').read_text())
  for f in project['state']['extraction']['fragments'].values():
   source=Path(f['source_image_reference']['image_path']);mask=ROOT/'04_Model_Assets/Panoramas_400/SAM_Extraction'/f['run_id']/f"{f['candidate_index']}-mask.png"
   image=Image.open(BytesIO(patch(source.read_bytes(),mask.read_bytes())))
   info=json.loads(image.info['SourcePatch']);self.assertGreater(info['coverage'],.95);self.assertEqual(image.getbands(),('R','G','B'))
 def test_empty_masks_have_no_rectangular_fallback(self):
  source=BytesIO();mask=BytesIO();Image.new('RGB',(20,20)).save(source,format='PNG');Image.new('L',(20,20)).save(mask,format='PNG')
  with self.assertRaises(ValueError):patch(source.getvalue(),mask.getvalue())
if __name__=='__main__':unittest.main()
