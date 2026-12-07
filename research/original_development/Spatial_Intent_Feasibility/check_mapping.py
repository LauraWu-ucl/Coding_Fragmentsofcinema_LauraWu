"""只检查中轴映射、锁定限制及旧尺度策略，不运行生产写入。"""
import unittest,json
from copy import deepcopy
import prototype as p
class MappingChecks(unittest.TestCase):
 def test_axis_mapping_and_lock_feedback(self):
  c=next(c for c in json.loads(p.PROJECT.read_text())['state']['canvases'] if c['title']=='Space 1');before=deepcopy(c);stair=next(n for n in c['state']['translation']['nodes'].values() if n['type']=='staircase');identity=stair['instance_id'];m={'summary':'Architectural axis test','constraints':[{'relation':'alignment','subjects':[identity],'target':None}],'spatial_policy':dict(enclosure='spacious',density='low',grouping='loose',circulation='generous',zoning='open_reception',furniture_scale='preserve',axis='central',stair_placement='central')}
  r=p.proposal(c,m);n=next(i['node'] for i in r['assembly']['instances'] if i['instance_id']==identity);self.assertAlmostEqual(n['position']['x'],r['assembly']['rooms'][0]['cx'],places=4);self.assertEqual(r['checks']['edit_validation']['errors'],[]);self.assertEqual(c,before)
  for i in r['assembly']['instances']:self.assertEqual(i['node']['dimensions'],c['state']['translation']['nodes'][i['instance_id']]['dimensions'])
  stair['transform_locked']=True;r=p.proposal(c,m);n=next(i['node'] for i in r['assembly']['instances'] if i['instance_id']==identity);self.assertEqual(n['position'],stair['position']);self.assertTrue(r['warnings']);self.assertTrue(any(x['status'] in ('partial','unfulfilled') for x in r['constraint_results']))
 def test_retained_enclosure_does_not_bypass_axis(self):
  c=next(c for c in json.loads(p.PROJECT.read_text())['state']['canvases'] if c['title']=='Space 1');m=p.authored_constraints(p.context(c));m['spatial_policy']=dict(enclosure='retain',density='low',grouping='tight',circulation='standard',zoning='open_reception',furniture_scale='preserve',axis='central',stair_placement='central');r=p.proposal(c,m);room=r['assembly']['rooms'][0];self.assertEqual(room['w'],c['state']['translation']['architectural_assembly']['rooms'][0]['w']);stair=next(i['node'] for i in r['assembly']['instances'] if i['node']['type']=='staircase');self.assertAlmostEqual(stair['position']['x'],room['cx'],places=4)
  landing=next(s for s in c['state']['translation']['assembly']['supports'].values() if s.get('replaces',{}).get('owner')==stair['instance_id']);landing['transform_locked']=True;before=deepcopy(landing);r=p.proposal(c,m);self.assertTrue(any(x['constraint']=='landing alignment' and x['status']=='partial' for x in r['constraint_results']));self.assertEqual(c['state']['translation']['assembly']['supports'][landing['support_id']],before)
 def test_explicit_side_policy_stays_compact(self):
  c=next(c for c in json.loads(p.PROJECT.read_text())['state']['canvases'] if c['title']=='Space 1');m=p.authored_constraints(p.context(c));m['spatial_policy']=dict(enclosure='compact',density='high',grouping='tight',circulation='standard',zoning='separate_stair_bay',furniture_scale='preserve',axis='none',stair_placement='side');r=p.proposal(c,m);self.assertEqual(r['spatial_metrics']['floor_area'],111.14);self.assertEqual(r['spatial_metrics']['living_zone_area'],41.99)
if __name__=='__main__':unittest.main()
