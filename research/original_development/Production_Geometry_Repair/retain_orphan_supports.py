# 只停用失去来源的旧派生落台；保留完整记录、尺寸、位置与原始修订以便恢复。
import json,urllib.request,http.cookiejar
from pathlib import Path
pid='b2eeb85d-33f5-4853-80e3-51bf0d5539a5';client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def api(path,data=None):
 with client.open(urllib.request.Request('http://127.0.0.1:8890'+path,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json','Origin':'http://127.0.0.1:8890'}),timeout=90) as r:return json.load(r)
api('/api/config');p=api('/api/project/'+pid);active=p['state']['active_canvas_id'];changed=[]
def update(action,payload):
 global p
 p=api('/api/update',dict(project_id=pid,revision=p['revision'],action=action,payload=payload))
for c in list(p['state']['canvases']):
 ids={f['fragment_id'] for f in c['state']['montage']['fragments'] if not f['deleted']};a=c['state']['translation'].get('assembly',{});obsolete=[k for k,v in a.get('supports',{}).items() if not v.get('removed') and v.get('replaces',{}).get('owner') and v['replaces']['owner'] not in ids]
 if not obsolete:continue
 update('switch_canvas',{'canvas_id':c['canvas_id']});a=p['state']['translation']['assembly']
 for k in obsolete:a['supports'][k]['removed']=True;a['supports'][k]['retained_reason']='Historical replacement landing belongs to a deleted source instance; retained but excluded from active geometry.';changed.append({'canvas_id':c['canvas_id'],'support_id':k})
 update('edit_translation',{'edits':[],'assembly':a})
if p['state']['active_canvas_id']!=active:update('switch_canvas',{'canvas_id':active})
Path(__file__).with_name('retained_supports.json').write_text(json.dumps({'revision':p['revision'],'retained_but_disabled':changed},indent=2));print('Retained inactive supports:',len(changed),'revision',p['revision'])
