"""仅检查新片段规则覆盖及显式编辑保护；不读取或改写用户项目。"""
import unittest
from copy import deepcopy
import translation

def fragment(name,category='Furniture'):
    return dict(fragment_id='instance:test',source_scene_id='source:test',architectural_category=category,authored=dict(name=name,architectural_category=category,attributes={}),base_size=[400,600],deleted=False,assets={'mask':{'sha256':'verified'}})

class RuleCoverageTests(unittest.TestCase):
    def test_aliases_and_numbered_labels(self):
        for name,kind in [('staircase','staircase'),('bigstaircase','staircase'),('big staircase 2','staircase'),('cabinet2','cabinet'),('sofa','sofa'),('Christmas tree','christmas_tree'),('side-table 3','side_table'),('arches','arch'),('columns','column')]:
            with self.subTest(name=name):self.assertEqual(translation.recommend(fragment(name)),kind)
    def test_category_precedes_ambiguous_name(self):
        self.assertEqual(translation.recommend(fragment('fragment 9','Arch')),'arch')
        self.assertEqual(translation.recommend(fragment('staircase','Column')),'column')
        self.assertIsNone(translation.recommend(fragment('unidentified object')))
    def test_explicit_rule_and_transform_protection(self):
        f=fragment('staircase');s={'montage':{'fragments':[f]},'translation':{'nodes':{}}};node=translation.prepare(s)[f['fragment_id']]
        node.update(type='arch',rule_mode='manual',manual_transform=True,transform_locked=True,position=dict(x=7,y=1,z=-2))
        before=deepcopy(node);translation.prepare(s)
        for key in ('type','position','rotation','dimensions','manual_transform','transform_locked'):self.assertEqual(node[key],before[key])
    def test_new_rules_are_editable_and_evidence_is_bounded(self):
        f=fragment('sofa');s={'montage':{'fragments':[f]},'translation':{'nodes':{}}};node=translation.prepare(s)[f['fragment_id']]
        for rule in ['side_table','sofa','christmas_tree','arch']:
            edited=deepcopy(node);edited.update(type=rule,rule_mode='manual',rule_assignment_evidence='Reviewed source cutout; authored volume.')
            translation.edit(s,{'instance_id':f['fragment_id'],'parameters':edited})
            self.assertEqual(s['translation']['nodes'][f['fragment_id']]['type'],rule)
        with self.assertRaises(ValueError):translation.edit(s,{'instance_id':f['fragment_id'],'parameters':{**edited,'rule_assignment_evidence':'x'*501}})
