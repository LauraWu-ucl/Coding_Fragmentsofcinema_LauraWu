"""B1 连接和洞口调整单独保存；原装配与 A 配置均只读。"""
from pathlib import Path
from datetime import datetime,timezone
import json,math,uuid
from assembly_config import digest
SCHEMA='fragments-of-cinema.corridors/1'
class CorridorStore:
 def __init__(self,root):self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True)
 def path(self,identity):
  if not isinstance(identity,str) or str(uuid.UUID(identity))!=identity:raise ValueError('Invalid connection layer ID')
  return self.root/(identity+'.json')
 def read(self,identity):return json.loads(self.path(identity).read_text())
 def save(self,layer,configuration,document):
  if layer.get('schema')!=SCHEMA or layer.get('configuration_id')!=configuration['configuration_id'] or layer.get('configuration_revision')!=configuration['revision'] or layer.get('project_id')!=document['project_id']:raise ValueError('Connection layer does not match saved assembly configuration')
  hashes=[s['geometry_hash'] for s in configuration['spaces']]
  if layer.get('source_geometry_hashes')!=hashes:raise ValueError('Source geometry hash mismatch')
  for s in configuration['spaces']:
   c=next((c for c in document['state']['canvases'] if c['canvas_id']==s['canvas_id']),None)
   if not c or c['state']['translation']['architectural_assembly']['geometry_hash']!=s['geometry_hash']:raise ValueError('Source canvas changed; rebuild connections')
  links=layer.get('connections',[]);checks=layer.get('validation',[]);boxes=layer.get('collision_boxes',[])
  if len(links)!=2 or len(checks)!=2 or not all(c.get('valid') is True for c in checks):raise ValueError('Both physical connections must pass geometry checks')
  if [c.get('connection_id') for c in links]!=[c['connection_id'] for c in configuration['connections']]:raise ValueError('Unknown connection identity')
  if not isinstance(boxes,list) or not 0<len(boxes)<=100000:raise ValueError('Invalid corridor geometry size')
  def valid_box(b):
   if not isinstance(b,dict) or b.get('role') not in ('support','barrier'):raise ValueError('Invalid collision role')
   if any(type(b.get(k)) not in (int,float) or not math.isfinite(b[k]) or abs(b[k])>100000 for k in ('x','y','z','w','h','d')) or any(b[k]<=0 for k in ('w','h','d')):raise ValueError('Invalid corridor box')
  for b in boxes:valid_box(b)
  known_by_canvas={c['canvas_id']:{b['id']:b for b in c['state']['translation']['architectural_assembly']['boxes']} for c in document['state']['canvases']}
  for cut in layer.get('opening_adjustments',[]):
   c=next((c for c in document['state']['canvases'] if c['canvas_id']==cut.get('canvas_id')),None)
   if c is None:raise ValueError('Unknown opening canvas')
   known=known_by_canvas[c['canvas_id']]
   if any(i not in known or not (known[i].get('original_boundary_id') or i).startswith('auth:boundary:') for i in cut.get('suppressed_box_ids',[])):raise ValueError('Only procedural enclosure walls may be adjusted')
   for b in cut.get('replacement_boxes',[]):valid_box(b)
   for identity in cut.get('suppressed_box_ids',[]):known.pop(identity)
   known.update({b['id']:b for b in cut.get('replacement_boxes',[])})
  identity=str(uuid.uuid4());result={**layer,'connection_layer_id':identity,'configuration_hash':digest(configuration),'created_at':datetime.now(timezone.utc).isoformat(),'validation_authority':'Local existing collision solver; player integration deferred to B2','player_traversal_implemented':False};path=self.path(identity);temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps(result,indent=2));temporary.replace(path);return result
