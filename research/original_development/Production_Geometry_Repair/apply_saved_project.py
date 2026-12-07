# 使用生产修订接口增量修复真实项目；绝不导入旧项目快照或覆盖二维构图。
from pathlib import Path
from copy import deepcopy
import urllib.request,http.cookiejar,json,sys
H=Path('/Users/wudi/Desktop/skills/Fragments_of_Cinema/01_Project_Code/hybrid_shell');sys.path.insert(0,str(H));from persistence_access import engine_build
PID='b2eeb85d-33f5-4853-80e3-51bf0d5539a5';root=H.parents[1];path=root/'05_Exports/Hybrid_Projects'/PID/'project.json'
jar=http.cookiejar.CookieJar();client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
def api(path,data=None):
 req=urllib.request.Request('http://127.0.0.1:8890'+path,data=None if data is None else json.dumps(data).encode(),headers={'Content-Type':'application/json','Origin':'http://127.0.0.1:8890'})
 with client.open(req,timeout=180) as response:return json.load(response)
health=api('/api/config');assert health['engine_build']==engine_build(),'Restart required: backend is older than the repaired files'
p=api('/api/project/'+PID);assert p['revision']==51,'Project changed since the revision-51 audit; inspect the newest state before proceeding'
before=deepcopy(p);assert len(p['state']['selection'])==10 and len(p['state']['extraction']['fragments'])==11
names={'Belle chair interior':'Space 1','Stair and landing study':'Space 2','Mixed-film workshop':'Space 3'}
ids={c['title']:c['canvas_id'] for c in p['state']['canvases']};assert [sum(not f['deleted'] for f in next(c for c in p['state']['canvases'] if c['title']==t)['state']['montage']['fragments']) for t in names]==[6,1,9]
def update(action,payload):
 global p
 p=api('/api/update',dict(project_id=PID,revision=p['revision'],action=action,payload=payload));print(action,p['revision'],flush=True)
for old,new in names.items():update('rename_canvas',{'canvas_id':ids[old],'title':new})
for old,new in names.items():
 update('switch_canvas',{'canvas_id':ids[old]});update('prepare_translation',{})
 edits=[]
 for f in p['state']['montage']['fragments']:
  if f['deleted']:continue
  kind=None;reason=None
  if old=='Mixed-film workshop' and f['authored']['name']=='staircase':kind='arch';reason='Explicit visual review: confirmed cutout contains a vaulted arch, despite its retained source name staircase. Authored arch volume; no pixel reconstruction.'
  elif old=='Belle chair interior' and f['authored']['name']=='cabinet':kind='side_table';reason='Explicit visual review: slim table with tabletop and legs. Original cabinet name and provenance retained; authored table geometry.'
  if kind:
   n=deepcopy(p['state']['translation']['nodes'][f['fragment_id']]);n.update(type=kind,rule_mode='manual',rule_assignment_evidence=reason);edits.append(dict(instance_id=f['fragment_id'],parameters=n))
 if edits:update('edit_translation',{'edits':edits})
 update('generate_assembly',{'replace_manual':True})
 a=p['state']['translation']['architectural_assembly'];assert len(a['instances'])=={'Space 1':6,'Space 2':1,'Space 3':9}[new] and not a['unsupported'];assert not a['constraints']['edit_validation']['errors']
# 保留原活动画布；名称、共享资产和二维数据按稳定身份逐项复核。
update('switch_canvas',{'canvas_id':before['state']['active_canvas_id']})
assert p['state']['selection']==before['state']['selection'];assert p['state']['project_assets']==before['state']['project_assets'];assert [c['canvas_id'] for c in p['state']['canvases']]==[c['canvas_id'] for c in before['state']['canvases']]
for old in before['state']['canvases']:
 new=next(c for c in p['state']['canvases'] if c['canvas_id']==old['canvas_id']);expected=deepcopy(old['state']['montage']);expected['title']=names[old['title']];assert new['state']['montage']==expected,'2D composition changed'
 for k,n in old['state']['translation']['nodes'].items():
  if n.get('manual_transform') or n.get('transform_locked'):
   for key in ['position','rotation','dimensions']:assert new['state']['translation']['nodes'][k][key]==n[key],(k,key)
Path(__file__).with_name('saved_result.json').write_text(json.dumps({'project_id':PID,'before_revision':before['revision'],'after_revision':p['revision'],'canvases':[{ 'canvas_id':c['canvas_id'],'title':c['title'],'instances':len(c['state']['translation']['architectural_assembly']['instances']),'geometry_hash':c['state']['translation']['architectural_assembly']['geometry_hash']} for c in p['state']['canvases']],'composition_and_shared_assets_preserved':True},indent=2));print('Saved; all 2D records, masks and protected transforms preserved')
