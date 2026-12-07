# 创建隔离验收项目；只重用真实审核片段，所有画布和装配由既有引擎重新生成。
from pathlib import Path
from copy import deepcopy
import sys,json,uuid
R=Path('/Users/wudi/Desktop/skills/Fragments_of_Cinema');sys.path[:0]=[str(R/'01_Project_Code/hybrid_shell'),str(R/'01_Project_Code')]
from project_data import ProjectData
from state import ProjectStore
import canvas_state,translation,assembly,workflow
from connected_worlds import ConnectedWorlds
from world_service import WorldService
folder=R/'05_Exports/Hybrid_Projects';candidates=[]
for p in folder.glob('*/project.json'):
 d=json.loads(p.read_text());s=d['state']
 if s['title'].startswith(('Milestone A','B3 acceptance')):continue
 for canvas in s.get('canvases') or s.get('film_worlds') or [dict(state=s)]:
  state={**s,**canvas['state']};nodes=state.get('translation',{}).get('nodes',{})
  for f in (state.get('montage') or {}).get('fragments',[]):
   n=nodes.get(f['fragment_id'],{})
   if f['deleted'] or not f['assets'].get('mask') or not n.get('type'):continue
   candidates.append(dict(f=f,node=n,state=state,document=d))
# 验收数据选择不进入生产引擎；不复制旧装配或布局。
mixed=next(x['document'] for x in candidates if x['document']['state']['title']=='Canvas workflow · mixed-film acceptance')['state'];mixed_items=[]
for f in mixed['montage']['fragments']:
 if not f['deleted']:mixed_items.append(next(x for x in candidates if x['document']['project_id']==next(c['document']['project_id'] for c in candidates if c['document']['state'] is mixed) and x['f']['fragment_id']==f['fragment_id']))
chair=next(x for x in candidates if x['node']['type']=='chair' and 'Belle' in x['document']['state']['title'])
stair=next(x for x in candidates if x['node']['type']=='staircase')
groups=[('Mixed-film workshop',mixed_items),('Belle chair interior',[chair]),('Stair and landing study',[stair])]
store=ProjectStore(folder,ProjectData(),None);doc=store.create('B3 acceptance · shared fragments / three authored canvases',canvas_model=True);s=doc['state'];sources={};fragments={};evidence={};canvases=[];lineage=[]
for title,items in groups:
 state=store.empty_state(s['title']);template=deepcopy(items[0]['state']['montage']);template['fragments']=[];template['connections']=[];template['title']=title;template['montage_id']=str(uuid.uuid4())
 for i,item in enumerate(items):
  f=deepcopy(item['f']);old_id=f['fragment_id'];fid=f['authored']['attributes'].get('library_fragment_id',old_id);f['fragment_id']='instance:'+str(uuid.uuid4());f['authored']['attributes']['library_fragment_id']=fid;f['position']={'x':template['canvas']['width']*(i+1)/(len(items)+1),'y':template['canvas']['height']/2};f['rotation']=0;f['layer_order']=i;f['deleted']=False;template['fragments'].append(f)
  source=f['source_scene_id'];shared=item['document']['state'].get('project_assets',{});scenes=shared.get('sources',item['state']['scenes']);sources[source]=deepcopy(scenes[source]);catalog=shared.get('fragments',item['state'].get('extraction',{}).get('fragments',{}))
  if fid in catalog:fragments[fid]=deepcopy(catalog[fid])
  else:evidence[fid]=canvas_state.evidence(f)
  lineage.append({'new_instance':f['fragment_id'],'source_fragment':fid,'source_id':source,'original_project':item['document']['project_id']})
 store.merge_montage(state,template);translation.prepare(state)
 for f,item in zip(template['fragments'],items):
  node=state['translation']['nodes'][f['fragment_id']];node['type']=item['node']['type'];node['rule_mode']='manual';node['manual_transform']=False;node['transform_locked']=False
 assembly.generate(state,True);report=workflow.assessment(state)
 if report['needs_update'] or report['errors']:raise ValueError(report)
 canvases.append(dict(canvas_id='canvas:'+str(uuid.uuid4()),title=title,state=canvas_state.local(state)))
s.update(project_assets=dict(selection=[x for x in sources if x in store.data.records],sources=sources,fragments=fragments,mask_evidence=evidence),canvases=canvases,active_canvas_id=canvases[0]['canvas_id']);canvas_state.project(s);canvas_state.validate_envelope(s);doc['state']=s;doc['state']['provenance']['b3_acceptance_lineage']=lineage
store.write(store.folder(doc['project_id'])/'revisions/00000000.json',dict(state=s));store.write(store.folder(doc['project_id'])/'project.json',doc)
service=ConnectedWorlds(store,R/'05_Exports/Connected_Worlds');status=service.status(doc['project_id']);assert all(c['ready'] for c in status['canvases']),status
for c in canvases:service.input(doc['project_id'],c['canvas_id'])
Path(__file__).with_name('acceptance.json').write_text(json.dumps(dict(project_id=doc['project_id'],canvases=status['canvases'],lineage=lineage),indent=2));print(json.dumps(status,indent=2))
