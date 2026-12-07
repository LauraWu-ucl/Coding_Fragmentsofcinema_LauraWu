"""同一片段的独立图层必须保持稳定来源、透明度、连接和 JSON 兼容性。"""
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

class InstanceTests(unittest.TestCase):
    def setUp(self):
        self.document=bridge.legacy.generate()
        self.document['schema_version']=bridge.SCHEMA
        self.base=self.document['fragments'][0]
    def add(self):
        f=deepcopy(self.base)
        f['authored']['attributes']['library_fragment_id']=bridge.library_id(self.base)
        f['fragment_id']='instance:'+str(uuid.uuid4());f['layer_order']=len(self.document['fragments'])
        f['position']['x']+=60;self.document['fragments'].append(f)
        return f
    def test_independent_instances_json_and_connections(self):
        a,b=self.add(),self.add();b['rotation']=33
        self.document['connections'].append(dict(id='instance-edge',**{'from':a['fragment_id'],'to':b['fragment_id']},kind='passage',enabled=True,origin='authored',attributes={}))
        restored=bridge.validate(json.loads(json.dumps(self.document)))
        self.assertNotEqual(a['fragment_id'],b['fragment_id']);self.assertEqual(a['assets'],b['assets'])
        self.assertEqual(restored,self.document);self.assertEqual(bridge.library_id(a),self.base['fragment_id'])
        self.assertNotEqual(a['rotation'],b['rotation'])
    def test_alias_registration_rebuilt_for_reload(self):
        f=self.add();bridge.validate(self.document);bridge.legacy.BY_ID.pop(f['fragment_id'])
        bridge.validate(json.loads(json.dumps(self.document)))
        self.assertEqual(bridge.legacy.BY_ID[f['fragment_id']]['assets'],self.base['assets'])
    def test_tampered_mask_and_unknown_base_rejected(self):
        f=self.add();f['assets']['cutout']['url']='/etc/passwd'
        with self.assertRaises(ValueError):bridge.validate(self.document)
        f['assets']=deepcopy(self.base['assets']);f['authored']['attributes']['library_fragment_id']='../../secret'
        with self.assertRaises(ValueError):bridge.validate(self.document)
    def test_invalid_alias_and_duplicate_ids_rejected(self):
        f=self.add();f['fragment_id']='instance:../../bad'
        with self.assertRaises(ValueError):bridge.validate(self.document)
        f['fragment_id']=self.base['fragment_id']
        with self.assertRaises(ValueError):bridge.validate(self.document)
        f['fragment_id']='instance:'+str(uuid.uuid4());f['authored']['attributes']=[]
        with self.assertRaisesRegex(ValueError,'authorship'):bridge.validate(self.document)
    def test_real_alpha_png(self):
        self.add();self.document['canvas'].update(width=640,height=400,transparent=True)
        for f in self.document['fragments']:f['position']={'x':320,'y':200};f['scale']={'x':.3,'y':.3}
        png=Image.open(BytesIO(bridge.legacy.render_png(self.document)))
        self.assertEqual(png.mode,'RGBA');self.assertEqual(png.getchannel('A').getextrema(),(0,255))
        self.assertEqual(json.loads(png.info['FragmentsOfCinema'])['fragments'][-1]['authored']['attributes']['library_fragment_id'],self.base['fragment_id'])
    def test_arrange_uses_base_clip_scores_and_preserves_edges(self):
        f=self.add();edges=deepcopy(self.document['connections'])
        result=bridge.arrange_project(dict(project=self.document,query='isolation',rule='tension',seed=42,count=len(self.document['fragments']),fragment_ids=[n['fragment_id'] for n in self.document['fragments']]))
        self.assertEqual(result['connections'],edges)
        self.assertIn('CLIP',result['generation']['layout_run']['selection_method'])
        self.assertEqual(result['fragments'][-1]['source_derived'],f['source_derived'])
if __name__=='__main__':unittest.main()
