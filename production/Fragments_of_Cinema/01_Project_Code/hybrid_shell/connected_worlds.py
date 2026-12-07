"""B3 项目级连接层：复用 B2 文件和空间引擎，源画布与项目修订只读。"""
from pathlib import Path
from copy import deepcopy
from threading import RLock
import sys,json,uuid,secrets,time
import canvas_state,workflow
from world_service import WorldService,approved
from state import RevisionConflict
ROOT=Path(__file__).resolve().parents[2];B2=ROOT/'01_Project_Code/multi_space'
sys.path.insert(0,str(B2))
from assembly_config import ConfigStore,plan,straight_placement,digest
from corridor_store import CorridorStore

class CanvasView:
 def __init__(self,store,cid):self.store,self.cid=store,cid
 def read(self,pid):
  doc=deepcopy(self.store.read(pid));s=doc['state']
  if not canvas_state.enabled(s) or self.cid not in [c['canvas_id'] for c in s['canvases']]:raise ValueError('Choose a canvas belonging to this project')
  s['active_canvas_id']=self.cid;canvas_state.project(s);return doc

class ConnectedWorlds:
 def __init__(self,store,root):self.store,self.root=store,Path(root);self.lock=RLock();self.views={};self.proposals={}
 def folder(self,pid):self.store.folder(pid);return self.root/pid
 def stores(self,pid):
  folder=self.folder(pid);return ConfigStore(folder/'configurations'),CorridorStore(folder/'connections')
 def status(self,pid):
  d=self.store.read(pid);items=[]
  for c in d['state'].get('canvases',[]):
   state=CanvasView(self.store,c['canvas_id']).read(pid)['state'];a=state.get('translation',{}).get('architectural_assembly');report=workflow.assessment(state);reasons=[]
   if not a:reasons.append('No saved assembly: Compose, then generate and save in Translate')
   elif report['needs_update']:reasons.append('Compose/Translate changed: regenerate and save this canvas in Translate')
   if report['unresolved']:reasons.append('Unassigned layers: assign supported rules in Translate')
   reasons.extend(report['errors'])
   if not report['supported']:reasons.append('No supported confirmed fragment instances')
   items.append(dict(canvas_id=c['canvas_id'],title=c['title'],geometry_hash=(a or {}).get('geometry_hash'),assembly_id=(a or {}).get('assembly_id'),assembly_digest=digest(a) if a else None,ready=not reasons,reasons=reasons))
  return dict(project_id=pid,title=d['state']['title'],revision=d['revision'],canvases=items,canvas_model=canvas_state.enabled(d['state']))
 def latest(self,pid):
  status=self.status(pid);p=self.folder(pid)/'latest.json'
  if not p.is_file():return dict(status=status,configuration=None,layer=None,stale=False,reasons=[])
  pointer=json.loads(p.read_text());configs,layers=self.stores(pid);c=json.loads(configs.path(pointer['configuration_id']).read_text());l=layers.read(pointer['connection_layer_id']);reasons=[];byid={v['canvas_id']:v for v in status['canvases']}
  if c['project_id']!=pid or l['project_id']!=pid or l['configuration_hash']!=digest(c):raise ValueError('Connected record integrity mismatch')
  for s in c['spaces']:
   current=byid.get(s['canvas_id'])
   if not current:reasons.append('A connected canvas was removed; select a replacement')
   elif not current['ready'] or current['assembly_digest']!=s.get('source_assembly_digest'):reasons.append(current['title']+': saved assembly changed or needs updating')
  return dict(status=status,configuration=c,layer=l,stale=bool(reasons),reasons=reasons)
 def input(self,pid,cid):
  item=next((c for c in self.status(pid)['canvases'] if c['canvas_id']==cid),None)
  if not item or not item['ready']:raise ValueError('Canvas unavailable: '+'; '.join((item or {}).get('reasons',['Unknown project canvas'])))
  return self.views.setdefault((pid,cid),WorldService(CanvasView(self.store,cid))).input(pid)
 def propose(self,p):
  if not isinstance(p.get('ordered'),list) or len(p['ordered'])!=3 or any(not isinstance(e,dict) for e in p['ordered']):raise ValueError('Choose three ordered canvas records')
  d=self.store.read(p['project_id'])
  if d['revision']!=p['revision']:raise RevisionConflict('Project changed; reload before generating')
  status=self.status(d['project_id']);available={x['canvas_id']:x for x in status['canvases']}
  for e in p['ordered']:
   if not available.get(e.get('canvas_id'),{}).get('ready'):raise ValueError('All three canvases must have current, supported saved assemblies')
  value=plan(d,p['ordered'],p['length']);value.update(configuration_id=str(uuid.uuid4()),revision=0)
  token=secrets.token_urlsafe(24);self.proposals[token]=dict(created=time.time(),value=value,status=status)
  return dict(proposal=token,configuration=value)
 def save(self,p):
  with self.lock,self.store.lock:
   if not isinstance(p.get('proposal'),str) or not isinstance(p.get('spaces'),list) or not isinstance(p.get('layer'),dict):raise ValueError('Invalid connected-world update')
   proposal=self.proposals.get(p['proposal'])
   if not proposal or time.time()-proposal['created']>600:raise ValueError('Generation proposal expired; regenerate')
   value=deepcopy(proposal['value']);pid=value['project_id'];d=self.store.read(pid)
   if p['project_id']!=pid or d['revision']!=value['project_revision']:raise RevisionConflict('Project changed during generation; reload and regenerate')
   value=straight_placement(value,p['spaces'],p['length']);current={x['canvas_id']:x for x in self.status(pid)['canvases']}
   # 版本是完整保存装配的摘要，不能只依赖可能相同的几何类型。
   for s in value['spaces']:
    item=current[s['canvas_id']]
    if not item['ready']:raise ValueError('Source canvas is no longer ready')
    s['source_assembly_digest']=item['assembly_digest'];s['source_project_revision']=d['revision']
    a=next(c for c in d['state']['canvases'] if c['canvas_id']==s['canvas_id'])['state']['translation']['architectural_assembly'];r=a['rooms'][0]
    for role in ['entry','exit']:
     q=s['ports'][role];local=q['local_position'];side=q['side'];expected=r['cx']+(1 if side=='east' else -1)*r['w']/2
     if abs(local[0]-expected)>.001 or abs(local[2]-r['cz'])>r['d']/2:raise ValueError('Portal does not belong to its enclosure')
   layer=deepcopy(p['layer']);layer['configuration_id']=value['configuration_id'];layer['configuration_revision']=0
   configs,layers=self.stores(pid)
   # 先在临时目录验证连接层，再提交配置；最后原子切换项目指针。
   import tempfile
   with tempfile.TemporaryDirectory() as folder:CorridorStore(folder).save(layer,value,d)
   saved=configs.save(value);layer['configuration_id']=saved['configuration_id'];layer['configuration_revision']=saved['revision'];savedlayer=layers.save(layer,saved,d)
   pointer=self.folder(pid)/'latest.json';old=json.loads(pointer.read_text()) if pointer.is_file() else None
   self.store.write(pointer,dict(project_id=pid,configuration_id=saved['configuration_id'],connection_layer_id=savedlayer['connection_layer_id'],previous=old))
   self.proposals.pop(p['proposal'],None);return dict(configuration=saved,layer=savedlayer)
 def static(self,path):
  local=Path(__file__).parent/'static/connected'
  if path in ['/connected/','/connected/app.js','/connected/style.css']:
   name='index.html' if path=='/connected/' else path.rsplit('/',1)[1];return (local/name).read_bytes(),{'html':'text/html','js':'text/javascript','css':'text/css'}[name.rsplit('.',1)[1]]
  if path=='/connected/shared-scene.mjs':return (Path(__file__).parent/'static/world/shared-scene.mjs').read_bytes()+b'\nexport {path as findSupportedPath};','text/javascript'
  if path=='/connected/controller.mjs':return approved().SHARED['/controller.mjs'].read_bytes(),'text/javascript'
  if path in ['/connected/corridors.mjs','/connected/playable.mjs']:
   text=(B2/path.rsplit('/',1)[1]).read_text().replace("'/world/shared-scene.mjs'","'/connected/shared-scene.mjs'").replace("'/controller.mjs'","'/connected/controller.mjs'").replace("'/corridors.mjs'","'/connected/corridors.mjs'");return text.encode(),'text/javascript'
  if path=='/connected/minimap.mjs':
   text=(B2/'app.js').read_text();start=text.index('// 小地图只描绘');end=text.index('// 显式重新排列',start)
   # 直接封装接受过的小地图实现，不产生第二套坐标映射算法。
   return ("export function createMinimap(viewport,configuration,inputs,connectionLayer){let minimap=null,mapSpaces=[],mapArrow=null;"+text[start:end]+"buildMinimap();return {update:updateMinimap,dispose:()=>minimap?.remove()};}").encode(),'text/javascript'
  return None
