"""真实确认片段的薄集成回归：来源、重复实例、透明导出及排列保持。"""
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import sys
import unittest
import uuid
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import bridge

class ConfirmedSAMTests(unittest.TestCase):
    def setUp(self):
        self.library=bridge.project_fragments('fe711490-61ad-4a69-b0d9-0ce6b6ce236d')
        self.document=bridge.import_selection({'selected_record_ids':[f['source_scene_id'] for f in self.library[:1]]})
    def add(self,base):
        node=deepcopy(base);node['fragment_id']='instance:'+str(uuid.uuid4())
        node['authored']['attributes']['library_fragment_id']=base['fragment_id']
        node['layer_order']=len(self.document['fragments']);self.document['fragments'].append(node)
        return node
    def test_multiple_sources_instances_and_persistence(self):
        self.assertGreaterEqual(len({f['source_scene_id'] for f in self.library}),2)
        a=self.add(self.library[0]);b=self.add(self.library[0]);b['rotation']=27;b['position']['x']=1830
        c=self.add(next(f for f in self.library if f['source_scene_id']!=a['source_scene_id']))
        self.document['connections']=[dict(id='sam-link',**{'from':a['fragment_id'],'to':c['fragment_id']},kind='passage',enabled=True,origin='authored',attributes={})]
        restored=bridge.validate(json.loads(json.dumps(self.document)))
        self.assertEqual(restored,self.document);self.assertEqual(a['assets'],b['assets']);self.assertNotEqual(a['rotation'],b['rotation'])
        # 模拟资产注册在重启后清空，必须从主项目恢复真实引用。
        fid=self.library[0]['fragment_id'];bridge.ORIGINALS.pop(fid);bridge.VARIANTS.pop(fid)
        bridge.validate(restored);self.assertIn(fid,bridge.ORIGINALS)
    def test_pixel_alpha_png_and_provenance(self):
        self.document['fragments']=[];node=self.add(self.library[0]);node['layer_order']=0
        self.document['canvas'].update(width=640,height=400,transparent=True)
        node['position']=dict(x=320,y=200);node['scale']=dict(x=.7,y=.7)
        for mode in ('original','pixel'):
            self.document['render']['mode']=mode
            image=Image.open(BytesIO(bridge.legacy.render_png(self.document)))
            self.assertEqual(image.getchannel('A').getextrema(),(0,255))
            metadata=json.loads(image.info['FragmentsOfCinema'])
            self.assertEqual(metadata['fragments'][0]['source_scene_id'],node['source_scene_id'])
        before=deepcopy(self.document['fragments'])
        bridge.project_fragments('fe711490-61ad-4a69-b0d9-0ce6b6ce236d')
        self.assertEqual(self.document['fragments'],before)
    def test_fullframes_remain_optional(self):
        # 全帧存在于库视图中，读取不会自动增加任何画布图层。
        before=deepcopy(self.document)
        assets=bridge.project_fragments('fe711490-61ad-4a69-b0d9-0ce6b6ce236d',True)
        self.assertTrue(any(f['fragment_id'].startswith('archive:') and f['assets']['mask'] is None for f in assets))
        self.assertEqual(self.document,before)

    def test_arrange_and_tamper_rejection(self):
        self.add(self.library[0]);before=deepcopy(self.document['fragments'][0])
        result=bridge.arrange_project(dict(project=self.document,query='test',rule='tension',seed=42,count=1,fragment_ids=[self.document['fragments'][-1]['fragment_id']]))
        self.assertEqual(result['fragments'][0],before)
        self.document['fragments'][-1]['assets']['cutout']['url']='/etc/passwd'
        with self.assertRaises(ValueError):bridge.validate(self.document)
        with self.assertRaises(ValueError):bridge.project_fragments('../../bad')

if __name__=='__main__':unittest.main()
