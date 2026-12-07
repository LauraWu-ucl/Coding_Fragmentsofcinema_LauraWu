"""聚焦测试受限解释器、身份边界与原有手工锁，不调用模型或写入生产。"""
import unittest,json
from pathlib import Path
from copy import deepcopy
import prototype as p
D=json.loads((Path(__file__).parent/'input_snapshot.json').read_text())
class ContractTests(unittest.TestCase):
 def test_reject_unknown_ids_and_coordinates(self):
  ctx=p.context(D['state']['canvases'][0]);value=p.authored_constraints(ctx)
  for edit in ['foreign','coordinates','code']:
   bad=deepcopy(value)
   if edit=='foreign':bad['constraints'][0]['subjects'][0]='another-project:scene'
   else:bad['constraints'][0][edit]=[1,2,3]
   with self.assertRaises(ValueError):p.validate(bad,ctx)
 def test_membership_keys_and_types(self):
  ctx=p.context(D['state']['canvases'][0]);branch=p.schema(ctx)['properties']['constraints']['items']['oneOf'][0];c={'relation':branch['properties']['relation']['enum'][0],'subjects':{k:True for k in branch['properties']['subjects']['properties']},'target':None}
  raw={'summary':'test','constraints':[c]};raw['constraints'][0]['subjects']['foreign']=False
  with self.assertRaises(ValueError):p.decode(json.dumps(raw),ctx)
 def test_locked_transform_and_dimensions_survive(self):
  c=deepcopy(next(c for c in D['state']['canvases'] if c['title']=='Space 3'));ids={f['fragment_id'] for f in c['state']['montage']['fragments'] if not f['deleted']};node=next(n for k,n in c['state']['translation']['nodes'].items() if k in ids and n['type']=='column');node['transform_locked']=True;before=deepcopy(node);out=p.proposal(c,p.authored_constraints(p.context(c)));after=next(i['node'] for i in out['assembly']['instances'] if i['instance_id']==node['instance_id'])
  for key in ['position','rotation','dimensions']:self.assertEqual(before[key],after[key])
 def test_snapshot_is_read_only(self):
  for c in D['state']['canvases']:
   before=deepcopy(c);p.proposal(c,p.authored_constraints(p.context(c)));self.assertEqual(c,before)
if __name__=='__main__':unittest.main()
