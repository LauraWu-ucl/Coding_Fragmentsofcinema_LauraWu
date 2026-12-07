"""仅检查临时尺度策略、源几何不变和锁保护；不写生产项目。"""
import unittest,json
from copy import deepcopy
import prototype as p
class AdaptiveChecks(unittest.TestCase):
 def test_contrasts_and_preservation(self):
  c=next(c for c in json.loads(p.PROJECT.read_text())['state']['canvases'] if c['title']=='Space 1');original=deepcopy(c);out=[]
  for e,z,d,g,ci in [('compact','separate_stair_bay','high','tight','standard'),('spacious','open_reception','low','loose','generous')]:
   m=p.authored_constraints(p.context(c));m['spatial_policy']=dict(enclosure=e,zoning=z,density=d,grouping=g,circulation=ci,furniture_scale='preserve');r=p.proposal(c,m);self.assertEqual(r['checks']['edit_validation']['errors'],[]);self.assertFalse(r['spatial_metrics']['source_furniture_scale_changed']);self.assertEqual(c,original);out.append(r)
  self.assertLess(out[0]['spatial_metrics']['floor_area'],out[1]['spatial_metrics']['floor_area']*.6)
  node=next(n for n in c['state']['translation']['nodes'].values() if n['type']=='chair');node['transform_locked']=True;before=deepcopy(node);r=p.proposal(c,m);after=next(i['node'] for i in r['assembly']['instances'] if i['instance_id']==node['instance_id']);self.assertEqual(after['position'],before['position']);self.assertEqual(after['rotation'],before['rotation']);self.assertEqual(after['dimensions'],before['dimensions'])
if __name__=='__main__':unittest.main()
