"""多空间仅保存外部变换与连接接口；不合并或改写单空间几何。"""
from pathlib import Path
from itertools import product
from hashlib import sha256
from datetime import datetime,timezone
import json,math,uuid
SCHEMA='fragments-of-cinema.multi-space/1'
def digest(value):return sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def bound(value):
    if not isinstance(value,dict) or set(value)!={'min','max'}:raise ValueError('Invalid rendered bounds')
    lo,hi=value['min'],value['max']
    if any(not isinstance(v,list) or len(v)!=3 for v in (lo,hi)):raise ValueError('Bounds need three axes')
    if any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>100000 for v in (lo,hi) for x in v) or any(a>=b for a,b in zip(lo,hi)):raise ValueError('Invalid bounds extent')
    return value

def point(p,transform,direction=False):
    angle=math.radians(transform['rotation_y']);c,s=math.cos(angle),math.sin(angle);x,y,z=p
    q=[c*x+s*z,y,-s*x+c*z]
    return q if direction else [v+transform['position'][i] for i,v in enumerate(q)]
def transformed(b,t):
    corners=[point(p,t) for p in product(*zip(b['min'],b['max']))]
    return dict(min=[min(p[i] for p in corners) for i in range(3)],max=[max(p[i] for p in corners) for i in range(3)])
def intersects(a,b,gap=0):return all(a['min'][i]<b['max'][i]+gap-1e-7 and b['min'][i]<a['max'][i]+gap-1e-7 for i in (0,2))
def port(a,side):
    # 现有洞口可复用；缺洞口时只记录待审核的接口，绝不暗中切墙。
    room=a['rooms'][0];holes=a.get('openings',{});available=holes.get(side,[])
    existing=next((h for h in available if h.get('bottom',0)==0),None)
    reference=existing or next((h for values in holes.values() for h in values if h.get('bottom',0)==0),None)
    width=reference.get('width') if reference else None;height=reference.get('height') if reference else None
    x=room['cx']+({'west':-1,'east':1}.get(side,0))*room['w']/2;z=room['cz']+({'north':-1,'south':1}.get(side,0))*room['d']/2
    if existing:
        if side in ('west','east'):z=existing['u']
        else:x=existing['u']
    normal={'west':[-1,0,0],'east':[1,0,0],'north':[0,0,-1],'south':[0,0,1]}[side]
    return dict(side=side,local_position=[x,0,z],local_normal=normal,width=width,height=height,opening_id=existing.get('id') if existing else None,status='existing_opening_requires_clearance_review' if existing else 'proposed_wall_cut_required',origin='saved_opening' if existing else 'authored_connection_reservation',walkable=False)

def plan(document,ordered,gap):
    if not isinstance(ordered,list) or len(ordered)!=3 or len({x.get('canvas_id') for x in ordered})!=3:raise ValueError('Choose three distinct saved canvases in order')
    if type(gap) not in (int,float) or not math.isfinite(gap) or not .1<=gap<=100:raise ValueError('Gap must be 0.1–100 design units')
    canvases={c['canvas_id']:c for c in document['state'].get('canvases',[])};placed=[];cursor=0
    for entry in ordered:
        canvas=canvases.get(entry.get('canvas_id'));a=(canvas or {}).get('state',{}).get('translation',{}).get('architectural_assembly')
        if not a:raise ValueError('Each canvas must have a saved assembly')
        if a['geometry_hash']!=entry.get('geometry_hash'):raise ValueError('Saved canvas changed; reload before assembling')
        local=bound(entry.get('bounds'));yaw=entry.get('rotation_y',0)
        if type(yaw) not in (int,float) or not math.isfinite(yaw) or abs(yaw)>360:raise ValueError('Invalid world rotation')
        t=dict(position=[0,0,0],rotation_y=yaw,scale=1);rotated=transformed(local,t)
        t['position']=[cursor-rotated['min'][0],0,-(rotated['min'][2]+rotated['max'][2])/2];world=transformed(local,t)
        # 保持单空间内部比例与高度；只沿世界 X 排列，尺寸来自实际渲染包围盒。
        ports={}
        for role,side in [('entry','west'),('exit','east')]:
            q=port(a,side);q.update(world_position=point(q['local_position'],t),world_normal=point(q['local_normal'],t,True));ports[role]=q
        placed.append(dict(canvas_id=canvas['canvas_id'],title=canvas['title'],assembly_id=a['assembly_id'],geometry_hash=a['geometry_hash'],local_bounds=local,world_bounds=world,world_transform=t,ports=ports,bounds_origin='rendered Three.js Box3; saved recipe reused',authorship='external assembly placement; source canvas unchanged'))
        cursor=world['max'][0]+gap
    if any(intersects(a['world_bounds'],b['world_bounds']) for i,a in enumerate(placed) for b in placed[:i]):raise ValueError('Overlapping spaces')
    links=[dict(connection_id='link:'+str(uuid.uuid4()),from_canvas=a['canvas_id'],from_port='exit',to_canvas=b['canvas_id'],to_port='entry',status='reserved_no_corridor',traversable=False,destination_material_canvas=b['canvas_id'],requirements=['Confirm interface location and opening dimensions','Cut/validate wall openings without blocked doorways','Provide supported floor, matching elevations and headroom','Build destination-source corridor and validate collision']) for a,b in zip(placed,placed[1:])]
    return dict(schema=SCHEMA,project_id=document['project_id'],project_revision=document['revision'],gap=gap,spaces=placed,connections=links,traversal_implemented=False,created_at=datetime.now(timezone.utc).isoformat())

class ConfigStore:
    def __init__(self,root):self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True)
    def path(self,identity):
        if str(uuid.UUID(identity))!=identity:raise ValueError('Invalid configuration identity')
        return self.root/(identity+'.json')
    def save(self,value,identity=None,revision=None):
        if identity:
            path=self.path(identity);old=json.loads(path.read_text())
            if type(revision) is not int or old['revision']!=revision:raise ValueError('Configuration revision conflict; reload before saving')
            if old['project_id']!=value['project_id']:raise ValueError('Configuration belongs to another project')
            rev=revision+1
        else:identity=str(uuid.uuid4());path=self.path(identity);rev=0
        result={**value,'configuration_id':identity,'revision':rev}
        # 独立配置每次保存留下不可覆盖的修订，方便次日恢复和对比。
        history=self.root/'revisions'/identity;history.mkdir(parents=True,exist_ok=True)
        revision_path=history/(str(rev).zfill(8)+'.json')
        if revision_path.exists():raise ValueError('Configuration revision already exists')
        revision_path.write_text(json.dumps(result,indent=2))
        tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(result,indent=2));tmp.replace(path);return result

# B2.2 外部布局兼容适配：所有源装配与内部对象变换保持只读。
def straight_placement(value,placements,length):
    if type(length) not in (int,float) or not math.isfinite(length) or not 1<=length<=12 or not isinstance(placements,list) or len(placements)!=3:raise ValueError('Invalid straight layout')
    for space,p in zip(value['spaces'],placements):
        if p.get('canvas_id')!=space['canvas_id']:raise ValueError('Canvas order changed')
        t=p.get('world_transform',{});position=t.get('position')
        if t.get('rotation_y')!=0 or t.get('scale')!=1 or not isinstance(position,list) or len(position)!=3 or any(type(n) not in (int,float) or not math.isfinite(n) or abs(n)>100000 for n in position):raise ValueError('Invalid external transform')
        space['world_transform']=t;space['world_bounds']=transformed(space['local_bounds'],t)
        for role in ('entry','exit'):
            q=p['ports'][role];side=q['side'];local=q['local_position']
            if side not in ('east','west') or len(local)!=3 or any(type(n) not in (int,float) or not math.isfinite(n) for n in local):raise ValueError('Invalid straight portal')
            space['ports'][role]=q
    if any(intersects(a['world_bounds'],b['world_bounds']) for i,a in enumerate(value['spaces']) for b in value['spaces'][:i]):raise ValueError('Overlapping straight spaces')
    for a,b in zip(value['spaces'],value['spaces'][1:]):
        x,y=a['ports']['exit']['world_position'],b['ports']['entry']['world_position']
        if abs(y[0]-x[0]-length)>.01 or abs(y[1]-x[1])>.01 or abs(y[2]-x[2])>.01:raise ValueError('Straight portals are not aligned')
    value.update(routing='straight',corridor_length=length);return value
