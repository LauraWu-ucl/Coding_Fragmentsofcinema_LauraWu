"""显式空间组装。二维投影只作设计初始化，构件与关系均为可编辑的作者规则。"""
from copy import deepcopy
import math,re,hashlib
import translation
MAPPING='montage-plan-v2 (authored perspective-depth interpretation; no metric reconstruction): X=(px-canvasW/2)/160; Z=(py-canvasH/2)/160; scale=clamp(displayHeight/480,.35,3); architectural yaw=-cardAngle snapped to 90 degrees; wall rows within 1.25 units align; .35-unit clearance nudges resolve overlaps.'
KINDS=('window_in_wall','on_floor','stair_to_landing','passage')
SUPPORT_KINDS=('floor','wall','landing','passage')

def rotate(v,r,inverse=False):
    # 与 Three.js Euler XYZ 相同；逆变换用于真实墙体局部开口坐标。
    x,y,z=v
    angles=[math.radians(r[a]) for a in ('x','y','z')]
    def axis(v,a,t):
        x,y,z=v;c,s=math.cos(t),math.sin(t)
        return ([x,c*y-s*z,s*y+c*z] if a==0 else [c*x+s*z,y,-s*x+c*z] if a==1 else [c*x-s*y,s*x+c*y,z])
    for a in ([0,1,2] if inverse else [2,1,0]):x,y,z=axis((x,y,z),a,-angles[a] if inverse else angles[a])
    return [x,y,z]

def world(entity,point):
    v=rotate(point,entity['rotation']);return [v[i]+entity['position'][a] for i,a in enumerate(('x','y','z'))]

def local(entity,point):return rotate([point[i]-entity['position'][a] for i,a in enumerate(('x','y','z'))],entity['rotation'],True)
def dims(w,h,d):return dict(width=w,height=h,depth=d)
def pos(x,y,z):return dict(x=x,y=y,z=z)
ZERO=pos(0,0,0)

def active_nodes(state):
    ids={f['fragment_id'] for f in (state.get('montage') or {}).get('fragments',[]) if not f['deleted'] and f['assets'].get('mask')}
    return {k:n for k,n in translation.prepare(state).items() if k in ids and n['type'] is not None}

def ensure(state):
    return state['translation'].setdefault('assembly',dict(schema_version=1,supports={},relationships={},mapping=None))

def support(identity,kind,name,position,dimensions,rotation=None,generated_by='manual',replaces=None):
    value=dict(support_id=identity,kind=kind,name=name,position=position,rotation=deepcopy(rotation or ZERO),dimensions=dimensions,removed=False,origin='authored',generated_by=generated_by)
    if replaces:value['replaces']=replaces
    return value

def entity(state,identity):
    nodes=active_nodes(state);a=ensure(state)
    if identity in nodes:return nodes[identity]
    s=a['supports'].get(identity)
    if not s or s['removed']:raise ValueError('Relationship endpoint unavailable: '+str(identity))
    return s

def entity_kind(e):return e.get('type',e.get('kind'))
def floor_top(e):return e['position']['y']+e['dimensions']['height']*(1 if 'instance_id' in e else .5)
def centre(e):
    p=[e['position'][a] for a in ('x','y','z')]
    if 'instance_id' in e:p=world(e,[0,e['dimensions']['height']/2,0])
    return p

def footprint(e,padding=0):
    w,d=e['dimensions']['width'],e['dimensions']['depth'];a=math.radians(e['rotation']['y']);hx=(abs(math.cos(a))*w+abs(math.sin(a))*d)/2+padding;hz=(abs(math.sin(a))*w+abs(math.cos(a))*d)/2+padding
    return [e['position']['x']-hx,e['position']['z']-hz,e['position']['x']+hx,e['position']['z']+hz]
def overlap(a,b):return min(a[2],b[2])>max(a[0],b[0])+1e-5 and min(a[3],b[3])>max(a[1],b[1])+1e-5

def apply(state,value):
    # 仅接受有界作者几何与当前项目 ID，绝不允许文件路径或替换电影来源。
    if not isinstance(value,dict) or value.get('schema_version')!=1:raise ValueError('Invalid assembly schema')
    supports=value.get('supports');relations=value.get('relationships')
    if not isinstance(supports,dict) or len(supports)>100 or not isinstance(relations,dict) or len(relations)>200:raise ValueError('Too many assembly structures or relationships')
    nodes=active_nodes(state)
    for identity,s in supports.items():
        if not re.fullmatch(r'auth:[A-Za-z0-9:_-]{1,180}',identity) or not isinstance(s,dict) or s.get('support_id')!=identity or s.get('kind') not in SUPPORT_KINDS:raise ValueError('Invalid authored structure')
        if not isinstance(s.get('name'),str) or len(s['name'])>160 or type(s.get('removed')) is not bool:raise ValueError('Invalid structure label or visibility')
        for key,axes,bounds in [('position',('x','y','z'),(-150,150)),('rotation',('x','y','z'),(-360,360)),('dimensions',('width','height','depth'),(.05,100))]:
            data=s.get(key)
            if not isinstance(data,dict) or set(data)!=set(axes):raise ValueError('Invalid structure '+key)
            if any(type(v) not in (int,float) or not math.isfinite(v) or not bounds[0]<=v<=bounds[1] for v in data.values()):raise ValueError('Structure parameter out of range')
        s['origin']='authored'
        if s.get('replaces'):
            if not isinstance(s['replaces'],dict):raise ValueError('Invalid replacement support')
            owner=s['replaces'].get('owner');part=s['replaces'].get('part')
            if owner not in state['translation']['nodes'] or part!='landing':raise ValueError('Unknown stair landing owner')
    # 已删除的画布实例保留历史端点，评估时报告缺失，不破坏保存。
    known=set(state['translation']['nodes'])|set(supports)
    for identity,r in relations.items():
        if not re.fullmatch(r'rel:[A-Za-z0-9:_-]{1,180}',identity) or not isinstance(r,dict) or r.get('id')!=identity or r.get('kind') not in KINDS or r.get('from') not in known or r.get('to') not in known or r['from']==r['to'] or type(r.get('enabled')) is not bool:raise ValueError('Invalid relationship endpoints or kind')
        parameters=r.get('parameters',{})
        if not isinstance(parameters,dict) or set(parameters)-{'width','headroom','sill_height','offset_u'}:raise ValueError('Invalid relationship parameters')
        for k,v in parameters.items():
            bounds=(-100,100) if k=='offset_u' else ((0,20) if k=='sill_height' else (.3,10))
            if type(v) not in (int,float) or not math.isfinite(v) or not bounds[0]<=v<=bounds[1]:raise ValueError('Relationship parameter out of range')
        r['origin']='authored'
    clean=deepcopy(value);clean.pop('warnings',None);state['translation']['assembly']=clean

def add_relation(state,payload):
    a=ensure(state);r=deepcopy(payload['relationship'])
    # 同类端点已有关系时更新，不产生重复的孔洞或地台。
    existing=next((old for old in a['relationships'].values() if old['kind']==r['kind'] and old['from']==r['from'] and old['to']==r['to']),None)
    if existing:r['id']=existing['id']
    a['relationships'][r['id']]=r;apply(state,a);align(state,r['id'])

def align(state,identity):
    a=ensure(state);r=a['relationships'][identity]
    if not r['enabled']:return
    source=entity(state,r['from']);target=entity(state,r['to']);kind=r['kind'];p=r.get('parameters',{})
    if kind=='window_in_wall':
        if entity_kind(source)!='window' or entity_kind(target)!='wall':raise ValueError('Embed a window instance in a wall')
        u=p.get('offset_u',local(target,centre(source))[0]);sill=p.get('sill_height',.9)
        base=target['position']['y']-(target['dimensions']['height']/2 if 'support_id' in target else 0)
        point=world(target,[u,0,0]);source['position']=pos(point[0],base+sill,point[2]);source['rotation']=deepcopy(target['rotation'])
    elif kind=='on_floor':
        if entity_kind(target) not in ('floor','landing','passage'):raise ValueError('Support furniture on a floor or landing')
        source['position']['y']=floor_top(target)
    elif kind=='stair_to_landing':
        if entity_kind(source)!='staircase' or entity_kind(target)!='landing':raise ValueError('Connect a staircase to a landing')
        h,d=source['dimensions']['height'],source['dimensions']['depth'];td=target['dimensions']
        exit=world(source,[0,h,-5*d/6]);offset=rotate([p.get('offset_u',0),-td['height']/2,-td['depth']/2],source['rotation'])
        target['position']=pos(*[exit[i]+offset[i] for i in range(3)]);target['rotation']=deepcopy(source['rotation'])
    elif kind=='passage':
        allowed=('wall','door','doorway','arch','floor','landing','staircase')
        if entity_kind(source) not in allowed or entity_kind(target) not in allowed:raise ValueError('Passages need architectural endpoints, not furniture or windows')

def add_landing(state,source_id):
    n=entity(state,source_id)
    if entity_kind(n)!='staircase':raise ValueError('Select a staircase first')
    a=ensure(state);sid='auth:landing:'+hashlib.sha256(source_id.encode()).hexdigest()[:16]
    if sid not in a['supports'] or (a['supports'][sid].get('generated_by')=='stair-rule' and not n.get('manual_transform') and not n.get('transform_locked')):
        h,d=n['dimensions']['height'],n['dimensions']['depth'];b=dict(x=0,y=2.78*h/3,z=-8.1*d/6,w=max(8.2,n['dimensions']['width']+.8),h=.44*h/3,d=6.2*d/6)
        if n.get('assembly_profile')=='compact':b.update(w=max(3,n['dimensions']['width']+.6),d=2.4)
        b.update({k:v for k,v in n.get('supports',{}).get('landing',{}).items() if k in b})
        a['supports'][sid]=support(sid,'landing','Authored landing · replaces 7875 landing',pos(*world(n,[b['x'],b['y'],b['z']])),dims(b['w'],b['h'],b['d']),deepcopy(n['rotation']),generated_by='stair-rule',replaces=dict(owner=source_id,part='landing'))
    rid='rel:landing:'+hashlib.sha256(source_id.encode()).hexdigest()[:16]
    a['relationships'][rid]=dict(id=rid,kind='stair_to_landing',**{'from':source_id,'to':sid},enabled=True,parameters={},origin='authored')
    align(state,rid);return sid

def generate(state,replace_manual=False):
    if replace_manual is not True:raise ValueError('Explicit regeneration permission is required')
    nodes=active_nodes(state);a=ensure(state);montage=state.get('montage')
    # 显式生成只更新派生布局；受保护的三维坐标、角度及尺寸原样保留。
    protected={k:deepcopy(n) for k,n in nodes.items() if n.get('transform_locked') or n.get('manual_transform')}
    if not nodes or not montage:raise ValueError('Compose confirmed fragments first')
    # 只替换布局生成的支撑；手动创建的结构仍然保留。
    a['supports']={k:v for k,v in a['supports'].items() if v.get('generated_by')!='montage-plan-v1'}
    a['relationships']={k:v for k,v in a['relationships'].items() if v.get('generated_by')!='montage-plan-v1'}
    canvas=montage['canvas'];ordered=[]
    # 重复柱列的浅透视画面可展开深度，保持两侧及相对偏移；明确记录人工投影假设。
    columns=[f for f in montage['fragments'] if not f['deleted'] and nodes.get(f['fragment_id'],{}).get('type')=='column']
    depth_factor=1.0
    if len(columns)>=4:
        sx=max(f['position']['x'] for f in columns)-min(f['position']['x'] for f in columns)
        sy=max(f['position']['y'] for f in columns)-min(f['position']['y'] for f in columns)
        depth_factor=round(min(3,max(1,sx/max(80,sy)/2.5)),4)
    for f in sorted(montage['fragments'],key=lambda f:(f['layer_order'],f['fragment_id'])):
        n=nodes.get(f['fragment_id'])
        if n is None:continue
        if n['instance_id'] in protected:
            ordered.append(n);continue
        scale=max(.35,min(3,f['base_size'][1]*abs(f['scale']['y'])/480));base=translation.defaults(n['type'],f)
        if n['type']=='arch':scale=max(1.05,scale)
        n['dimensions']={k:round(max(.1,min(30,v*scale*(abs(f['scale']['x']/f['scale']['y']) if k=='width' else 1))),5) for k,v in base.items()}
        n['position']=pos(round(max(-70,min(70,(f['position']['x']-canvas['width']/2)/160)),5),0,round(max(-70,min(70,(f['position']['y']-canvas['height']/2)/160*depth_factor)),5))
        angle=-f['rotation'];angle=((angle+180)%360)-180
        if n['type'] in ('window','wall','door','doorway','arch','staircase'):angle=round(angle/90)*90
        n['rotation']=pos(0,angle,0)
        if n['type']=='staircase':
            # 人体尺度与可爬踏步限制只用于显式再生成；锁定和手工变换在上方已跳过。
            n['dimensions']['height']=min(4.2,max(2.4,n['dimensions']['height']))
            n['dimensions']['width']=min(8,max(2.6,n['dimensions']['width']))
            n['dimensions']['depth']=min(9,max(5.4,n['dimensions']['depth']))
            n['steps']=max(12,min(32,math.ceil(n['dimensions']['height']/.24)))
        ordered.append(n)
    # 将同向的相邻窗口行合并为真实墙面，不以二维重叠假定空间连通。
    rows=[]
    for n in sorted((n for n in ordered if n['type']=='window'),key=lambda n:(n['rotation']['y'],n['position']['z'],n['position']['x'],n['instance_id'])):
        row=next((r for r in rows if r[0]['rotation']['y']==n['rotation']['y'] and abs(r[0]['position']['z']-n['position']['z'])<=1.25),None)
        if row is None:rows.append([n])
        else:row.append(n)
    for index,row in enumerate(rows):
        yaw=row[0]['rotation']['y'];basis=dict(position=pos(0,0,sorted(n['position']['z'] for n in row)[len(row)//2]),rotation=pos(0,yaw,0))
        items=sorted([(local(basis,[n['position']['x'],0,n['position']['z']])[0],n) for n in row],key=lambda pair:(pair[0],pair[1]['instance_id']))
        right=-float('inf');locations=[]
        for u,n in items:
            u=max(u,right+n['dimensions']['width']/2+.35);right=u+n['dimensions']['width']/2;locations.append((u,n))
        lo=min(u-n['dimensions']['width']/2 for u,n in locations)-.6;hi=max(u+n['dimensions']['width']/2 for u,n in locations)+.6
        height=max(.9+n['dimensions']['height'] for _,n in locations)+.4;sid='auth:wall:montage:'+str(index)
        wall=support(sid,'wall','Authored wall '+str(index+1),pos(*world(basis,[(lo+hi)/2,height/2,0])),dims(hi-lo,height,.3),basis['rotation'],'montage-plan-v1');a['supports'][sid]=wall
        for u,n in locations:
            rid='rel:window:'+hashlib.sha256(n['instance_id'].encode()).hexdigest()[:16]
            r=dict(id=rid,kind='window_in_wall',**{'from':n['instance_id'],'to':sid},enabled=True,parameters=dict(offset_u=u-(lo+hi)/2,sill_height=.9),origin='authored',generated_by='montage-plan-v1');a['relationships'][rid]=r;align(state,rid)
    # 有界确定性避让：保持 X 顺序，必要时沿 +Z 移动，留下 .35 单位净空。
    barriers=[s for s in a['supports'].values() if not s['removed'] and s['kind']=='wall'];placed=[]
    for n in ordered:
        # 柱列交由最终人体尺度装配统一避让，避免归一化前把透视分组推成锯齿。
        if n['type'] in ('window','floor','column','staircase'):continue
        for attempt in range(180):
            collisions=[e for e in barriers+placed if overlap(footprint(n,.18),footprint(e,.18))]
            if not collisions:break
            n['position']['z']=max(footprint(e,.18)[3]+(footprint(n,.18)[3]-footprint(n,.18)[1])/2+.2 for e in collisions)
        placed.append(n)
    bounds=[footprint(n,.7) for n in ordered]+[footprint(s,.7) for s in barriers]
    # 共享地板包含 7875 原有地台后再替换，避免共面重复或截断入口。
    for n in ordered:
        if n['type']=='staircase':
            d=n['dimensions']['depth'];ground=dict(position=pos(*world(n,[0,0,3*d/6])),rotation=n['rotation'],dimensions=dims(13,.3,13*d/6))
            if n.get('assembly_profile')=='compact':ground=dict(position=pos(*world(n,[0,0,-d/3-.8])),rotation=n['rotation'],dimensions=dims(max(4,n['dimensions']['width']+1),.3,d+3.2))
            bounds.append(footprint(ground,.7))
    x0=min(b[0] for b in bounds);z0=min(b[1] for b in bounds);x1=max(b[2] for b in bounds);z1=max(b[3] for b in bounds)
    if x1-x0>100 or z1-z0>100:raise ValueError('Montage layout exceeds 100 units; reduce composition scale or spread')
    sid='auth:floor:montage';a['supports'][sid]=support(sid,'floor','Authored shared floor',pos((x0+x1)/2,-.15,(z0+z1)/2),dims(max(2,x1-x0),.3,max(2,z1-z0)),generated_by='montage-plan-v1')
    for n in ordered:
        if n['type'] in ('chair','sofa','side_table','christmas_tree','cabinet','column','bollard','staircase'):
            rid='rel:floor:'+hashlib.sha256(n['instance_id'].encode()).hexdigest()[:16]
            a['relationships'][rid]=dict(id=rid,kind='on_floor',**{'from':n['instance_id'],'to':sid},enabled=True,parameters={},origin='authored',generated_by='montage-plan-v1');align(state,rid)
        if n['type']=='staircase':add_landing(state,n['instance_id'])
    # 仅采用用户已经明确创建的 passage 边；其他视觉邻近不生成连接。
    for edge in montage.get('connections',[]):
        if edge['kind']=='passage' and edge['enabled'] and edge['from'] in nodes and edge['to'] in nodes:
            rid='rel:compose:'+hashlib.sha256(edge['id'].encode()).hexdigest()[:16]
            a['relationships'][rid]=dict(id=rid,kind='passage',**{'from':edge['from'],'to':edge['to']},enabled=True,parameters=dict(width=1.4,headroom=2.3),origin='authored',generated_by='montage-plan-v1')
    # 最后再使用原有实例验证器，越界布局整体失败而不是保存不可加载的项目。
    for identity,node in nodes.items():translation.edit(state,dict(instance_id=identity,parameters=node,generated=True))
    a['mapping']=MAPPING;apply(state,a)
    for identity,saved in protected.items():
        for key in ('position','rotation','dimensions'):state['translation']['nodes'][identity][key]=deepcopy(saved[key])
    state['translation']['generation']={'compose_snapshot':compose_snapshot(state),'protected_ids':sorted(protected),'mapping':MAPPING,'depth_interpretation':{'factor':depth_factor,'origin':'Authored perspective-depth expansion for repeated column groups; not metric recovery'}}
    # 显式生成保存唯一建筑装配；Explore 不再另作空间布置。
    from architectural_engine import generate
    generate(state)


def compose_snapshot(state):
    # 有序快照只追踪空间输入；不因改标题或选择来源而误报布局过期。
    m=state.get('montage') or {}
    return {'fragments':[[f['fragment_id'],f['position'],f['scale'],f['rotation'],f['base_size']] for f in sorted(m.get('fragments',[]),key=lambda f:f['fragment_id']) if not f['deleted']], 'connections':m.get('connections',[])}



def evaluate(state):
    nodes=active_nodes(state);a=ensure(state);warnings=[];openings={};suppressed={};derived=[];statuses={}
    for s in a['supports'].values():
        if s.get('replaces'):suppressed.setdefault(s['replaces']['owner'],[]).append(s['replaces']['part'])
    def warn(r,text):warnings.append(text);statuses[r['id']]=text
    for r in a['relationships'].values():
        if not r['enabled']:statuses[r['id']]='Disabled';continue
        try:source=entity(state,r['from']);target=entity(state,r['to'])
        except ValueError as e:warn(r,str(e));continue
        kind=r['kind'];p=r.get('parameters',{});statuses[r['id']]='Valid'
        if any(abs(e['rotation'][axis])>.1 for e in (source,target) for axis in ('x','z')):
            warn(r,'Relationship needs upright elements; reset X/Z rotation before alignment');continue
        if kind=='window_in_wall':
            if entity_kind(source)!='window' or entity_kind(target)!='wall':warn(r,'Window relationship requires a window and a wall');continue
            point=local(target,centre(source));nd=source['dimensions'];td=target['dimensions'];base=-td['height']/2 if 'support_id' in target else 0
            if abs(point[2])>.1 or abs(source['rotation']['y']-target['rotation']['y'])>1:warn(r,'Window detached from wall; Apply relationship to reseat it');continue
            clearance=max(nd.values())/(source.get('resolution',24)*2)+.025
            hole=dict(id=r['id'],x=point[0],y=point[1],width=nd['width']+2*clearance,height=nd['height']+2*clearance)
            if abs(hole['x'])+hole['width']/2>td['width']/2 or hole['y']-hole['height']/2<base or hole['y']+hole['height']/2>base+td['height']:warn(r,'Window exceeds its wall; enlarge wall or edit sill/offset')
            openings.setdefault(r['to'],[]).append(hole)
        elif kind=='on_floor':
            # 共享地板完全包含原型地台时抑制原地台，防止共面重复。
            if entity_kind(source)=='staircase':
                h,d=source['dimensions']['height'],source['dimensions']['depth']
                ground=dict(position=pos(*world(source,[0,-.23*h/3,3*d/6])),rotation=source['rotation'],dimensions=dims(13,.46*h/3,13*d/6))
                gb,tb=footprint(ground),footprint(target)
                if tb[0]<=gb[0] and tb[1]<=gb[1] and tb[2]>=gb[2] and tb[3]>=gb[3]:suppressed.setdefault(r['from'],[]).append('ground')
            if entity_kind(target) not in ('floor','landing','passage'):warn(r,'Support target is not a floor or landing');continue
            if abs(source['position']['y']-floor_top(target))>.08:warn(r,'Object is not on its floor; Apply relationship to align elevation')
            sf,tf=footprint(source),footprint(target)
            if sf[0]<tf[0]-.08 or sf[2]>tf[2]+.08 or sf[1]<tf[1]-.08 or sf[3]>tf[3]+.08:warn(r,'Object extends beyond its support; enlarge floor or move object')
        elif kind=='stair_to_landing':
            if entity_kind(source)!='staircase' or entity_kind(target)!='landing':warn(r,'Stair relationship needs staircase and landing');continue
            exit=world(source,[0,source['dimensions']['height'],-5*source['dimensions']['depth']/6]);near=world(target,[0,target['dimensions']['height']/2,target['dimensions']['depth']/2])
            if math.dist(exit,near)>.08:warn(r,'Stair/landing gap or elevation mismatch; Apply relationship to reconnect')
    # 通道生成只由显式关系触发；零长度、不同标高或阻挡路径都给出可操作反馈。
    for r in a['relationships'].values():
        if not r['enabled'] or r['kind']!='passage' or statuses.get(r['id'])!='Valid':continue
        try:source=entity(state,r['from']);target=entity(state,r['to'])
        except ValueError:continue
        allowed=('floor','landing','passage','wall','door','doorway','arch','staircase')
        if entity_kind(source) not in allowed or entity_kind(target) not in allowed:warn(r,'Passage needs architectural endpoints, not windows/furniture');continue
        if any(entity_kind(e) in ('door','staircase') for e in (source,target)):
            warn(r,'Use an open doorway/arch or the staircase landing as the passage endpoint');continue
        width=r.get('parameters',{}).get('width',1.4);headroom=r.get('parameters',{}).get('headroom',2.3);points=[];valid=True
        for endpoint,other in [(source,target),(target,source)]:
            if entity_kind(endpoint)=='wall':
                td=endpoint['dimensions'];base=-td['height']/2 if 'support_id' in endpoint else 0;preferred=local(endpoint,centre(other))[0]
                holes=openings.get(endpoint.get('support_id',endpoint.get('instance_id')),[])
                candidates=[preferred,0]+[i*.25 for i in range(-int(td['width']*2),int(td['width']*2)+1)]
                free=[u for u in candidates if abs(u)+width/2+.1<td['width']/2 and not any(abs(u-h['x'])<(width+h['width'])/2+.12 and h['y']-h['height']/2<base+headroom for h in holes)]
                if not free:warn(r,'No clear wall portal; enlarge wall or reduce passage width');valid=False;break
                u=min(free,key=lambda u:(abs(u-preferred),u));key=endpoint.get('support_id',endpoint.get('instance_id'));openings.setdefault(key,[]).append(dict(id=r['id'],x=u,y=base+headroom/2,width=width,height=headroom))
                points.append(world(endpoint,[u,base,0]))
            else:points.append([endpoint['position']['x'],floor_top(endpoint) if entity_kind(endpoint) in ('floor','landing','passage') else endpoint['position']['y'],endpoint['position']['z']])
        if not valid:continue
        start,end=points;length=math.hypot(end[0]-start[0],end[2]-start[2])
        # 通道必须穿过开口法向，不能沿墙面或穿过门柱。
        if length>.15:
            for endpoint in (source,target):
                if entity_kind(endpoint) not in ('wall','doorway','arch'):continue
                direction=rotate([(end[0]-start[0])/length,0,(end[2]-start[2])/length],endpoint['rotation'],True)
                if abs(direction[2])<.85:warn(r,'Passage approaches opening obliquely; align endpoints with its normal');valid=False;break
                if entity_kind(endpoint) in ('doorway','arch'):
                    margin=max(endpoint['dimensions'].values())/endpoint.get('resolution',24)
                    limit=.76 if entity_kind(endpoint)=='doorway' else .64
                    max_h=.88 if entity_kind(endpoint)=='doorway' else .55
                    if width>endpoint['dimensions']['width']*limit-margin or headroom>endpoint['dimensions']['height']*max_h-margin:
                        warn(r,'Passage exceeds clear opening; reduce width/headroom or enlarge endpoint');valid=False;break
            if not valid:continue
        if abs(start[1]-end[1])>.12:warn(r,'Passage levels differ; add a stair/landing relationship');continue
        if length<.15:statuses[r['id']]='Endpoints already touch; no duplicate passage';continue
        rect=[min(start[0],end[0])-width/2,min(start[2],end[2])-width/2,max(start[0],end[0])+width/2,max(start[2],end[2])+width/2]
        floors=[s for s in a['supports'].values() if not s['removed'] and s['kind'] in ('floor','landing') and abs(floor_top(s)-start[1])<.08]
        if any((lambda b:b[0]<=rect[0] and b[1]<=rect[1] and b[2]>=rect[2] and b[3]>=rect[3])(footprint(f)) for f in floors):statuses[r['id']]='Valid · existing floor covers passage; no duplicate support';continue
        blocked=False
        for n in list(nodes.values())+[s for s in a['supports'].values() if not s['removed'] and s['kind']=='wall']:
            if n.get('instance_id',n.get('support_id')) in (r['from'],r['to']) or entity_kind(n)=='window':continue
            if overlap(rect,footprint(n)) and n['position']['y']<=start[1]+headroom and n['position']['y']+n['dimensions']['height']>=start[1]+.2:blocked=True;warn(r,'Passage intersects '+n.get('instance_id',n.get('support_id'))+'; reposition endpoints or obstacle');break
        if blocked:continue
        # 从平台边缘开始，避免桥接地板与原平台的重复面积。
        dx,dz=(end[0]-start[0])/length,(end[2]-start[2])/length
        for i,e in enumerate((source,target)):
            if entity_kind(e) not in ('floor','landing','passage'):continue
            direction=rotate([dx,0,dz],e['rotation'],True);extent=min(e['dimensions']['width']/max(1e-9,2*abs(direction[0])),e['dimensions']['depth']/max(1e-9,2*abs(direction[2])))
            sign=1 if i==0 else -1;points[i]=[points[i][0]+sign*dx*extent,points[i][1],points[i][2]+sign*dz*extent]
        start,end=points;length=(end[0]-start[0])*dx+(end[2]-start[2])*dz
        if length<=.05:statuses[r['id']]='Supports touch/overlap; no duplicate passage';continue
        item=support('auth:passage:'+hashlib.sha256(r['id'].encode()).hexdigest()[:16],'passage','Authored passage',pos((start[0]+end[0])/2,start[1]-.12,(start[2]+end[2])/2),dims(width,.24,length),pos(0,math.degrees(math.atan2(dx,dz)),0),'relationship');item['relationship_id']=r['id'];derived.append(item)
    # 无效连接不切割墙孔，人工覆盖保留并显示连接偏差。
    for identity,holes in openings.items():
        openings[identity]=[h for h in holes if a['relationships'][h['id']]['kind']!='passage' or statuses[h['id']].startswith(('Valid','Endpoints'))]
    for item in derived:
        override=a['supports'].get(item['support_id'])
        if override and not override['removed'] and any(override[k]!=item[k] for k in ('position','rotation','dimensions')):
            warnings.append('Edited passage differs from its endpoints; remove override and reapply relationship to regenerate')
    for identity,holes in openings.items():
        for i,h in enumerate(holes):
            if any(abs(h['x']-o['x'])<(h['width']+o['width'])/2 and abs(h['y']-o['y'])<(h['height']+o['height'])/2 for o in holes[i+1:]):warnings.append('Overlapping wall openings: '+identity)
    # 自动构件及手工构件的异常重叠可见，正常窗墙嵌合、楼板接触不算冲突。
    body=[n for n in nodes.values() if n['type'] not in ('window','floor')]+[s for s in a['supports'].values() if not s['removed'] and s['kind']=='wall']
    for i,n in enumerate(body):
        for other in body[i+1:]:
            if overlap(footprint(n,-.03),footprint(other,-.03)) and min(centre(n)[1]+n['dimensions']['height']/2,centre(other)[1]+other['dimensions']['height']/2)>max(centre(n)[1]-n['dimensions']['height']/2,centre(other)[1]-other['dimensions']['height']/2)+.15:warnings.append('Possible intersection: '+n.get('instance_id',n.get('support_id'))+' / '+other.get('instance_id',other.get('support_id')))
    return dict(openings=openings,suppressed=suppressed,derived_supports=derived,statuses=statuses,warnings=list(dict.fromkeys(warnings)))
