"""针对真实已确认推理结果检查透明度、像素来源、持久化与安全边界。"""
import json
from pathlib import Path
import sys
import tempfile
import unittest
import numpy as np
from PIL import Image, ImageOps
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
from sam_extraction import ExtractionService, digest
from project_data import ProjectData
from state import ProjectStore, RevisionConflict
PROJECT=Path(__file__).resolve().parents[3]

class ExtractionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=ProjectData()
        cls.service=ExtractionService(cls.data,PROJECT/'04_Model_Assets/Panoramas_400/SAM_Extraction')
        cls.document=json.loads((PROJECT/'05_Exports/Hybrid_Projects/fe711490-61ad-4a69-b0d9-0ce6b6ce236d/project.json').read_text())

    def test_real_alpha_and_original_pixels(self):
        fragments=list(self.document['state']['extraction']['fragments'].values())
        self.assertGreaterEqual(len(fragments),4)
        self.assertGreaterEqual(len({f['source_provenance']['film_title'] for f in fragments}),2)
        for fragment in fragments:
            run=self.service.load_run(fragment['run_id']);c=fragment['mask'];i=fragment['candidate_index']
            self.assertEqual(run['source_id'],fragment['source_id'])
            mask=np.array(Image.open(self.service.asset(run['run_id'],i,'mask.png')))
            cut=np.array(Image.open(self.service.asset(run['run_id'],i,'cutout.png')))
            x0,y0,x1,y1=c['crop_bbox']
            original=ImageOps.exif_transpose(Image.open(fragment['source_image_reference']['image_path'])).convert('RGB')
            rgb=np.array(original)[y0:y1,x0:x1]
            self.assertTrue(np.array_equal(cut[:,:,:3],rgb))
            self.assertTrue(np.array_equal(cut[:,:,3],mask[y0:y1,x0:x1]))
            self.assertEqual(set(np.unique(cut[:,:,3])),{0,255})
            self.assertEqual(digest(self.service.asset(run['run_id'],i,'cutout.png')),c['cutout_sha256'])

    def test_revision_restart_export_and_undo(self):
        # 隔离项目库验证真实资产引用，避免测试改变用户当前修订。
        with tempfile.TemporaryDirectory() as directory:
            store=ProjectStore(directory,self.data,lambda *args:None);store.extraction=self.service
            document=json.loads(json.dumps(self.document));folder=store.folder(document['project_id']);(folder/'revisions').mkdir(parents=True)
            document['undo_stack']=[];document['redo_stack']=[]
            store.write(folder/'project.json',document);store.write(folder/'revisions'/f"{document['revision']:08d}.json",{'state':document['state']})
            original=json.dumps(document['state']['montage'],sort_keys=True)
            changed=store.update(document['project_id'],document['revision'],'rename',{'title':'SAM persistence validation'})
            restarted=ProjectStore(directory,self.data,lambda *args:None)
            self.assertEqual(restarted.read(document['project_id']),changed)
            self.assertEqual(changed['state']['extraction'],document['state']['extraction'])
            self.assertEqual(json.dumps(changed['state']['montage'],sort_keys=True),original)
            with self.assertRaises(RevisionConflict):store.update(document['project_id'],document['revision'],'rename',{'title':'stale'})
            undone=store.update(document['project_id'],changed['revision'],'undo',{})
            self.assertEqual(undone['state']['extraction'],document['state']['extraction'])

    def test_prompt_and_asset_validation(self):
        for payload in [{'points':[]},{'points':[{'x':999,'y':1,'label':1}]},{'box':[1,1,1,2]},{'points':[{'x':1,'y':1,'label':0}]}]:
            with self.assertRaises(ValueError):self.service.prompts(payload,100,100)
        with self.assertRaises(ValueError):self.service.load_run('../../etc/passwd')
        fragment=next(iter(self.document['state']['extraction']['fragments'].values()))
        with self.assertRaises(ValueError):self.service.asset(fragment['run_id'],0,'../../project.json')
        with self.assertRaises(ValueError):self.service.verified_fragment(self.document['state'],'wrong-project',fragment)
        self.assertEqual(len(self.data.records),400)

if __name__=='__main__':unittest.main()
