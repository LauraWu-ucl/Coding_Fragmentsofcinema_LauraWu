"""显式生成并保存唯一建筑装配；不按电影标题分支，不把作者规则称为重建。"""
from copy import deepcopy
import hashlib,json,math

SCHEMA='fragments-of-cinema.architecture/1'
ARCHETYPES=('auto','kitchen','domestic','vertical','custom')

def fingerprint(value):
    # 浏览器把 0.0 编码为 0；数字规范化避免同一几何产生假版本差异。
    def canonical(v):
        if isinstance(v,float) and v.is_integer():return int(v)
        if isinstance(v,dict):return {k:canonical(x) for k,x in v.items()}
        if isinstance(v,list):return [canonical(x) for x in v]
        return v
    return hashlib.sha256(json.dumps(canonical(value),sort_keys=True,separators=(',',':')).encode()).hexdigest()

def suggest(state):
    # 只使用已确认的用户名称、类别和几何规则，建议允许人工覆盖。
    fs=[f for f in (state.get('montage') or {}).get('fragments',[]) if not f['deleted']]
    words=' '.join(f['authored'].get('name','').lower() for f in fs)
    types=[state.get('translation',{}).get('nodes',{}).get(f['fragment_id'],{}).get('type') for f in fs]
    if 'staircase' in types:return 'vertical','Confirmed staircase requires vertical circulation'
    if any(w in words for w in ('kitchen','island','oven','worktop')):return 'kitchen','User fragment names indicate a work / food-preparation interior'
    if 'chair' in types:return 'domestic','Confirmed seating suggests a domestic / occupied interior'
    return 'custom','Insufficient spatial evidence; custom enclosure is an authored assumption'

def configure(state,settings):
    if not isinstance(settings,dict):raise ValueError('Invalid architectural settings')
    kind=settings.get('archetype','auto')
    if kind not in ARCHETYPES:raise ValueError('Unknown spatial archetype')
    clearance=settings.get('clearance',.8);height=settings.get('room_height',3.0)
    if type(clearance) not in (int,float) or not .55<=clearance<=2:raise ValueError('Clearance must be 0.55–2 units')
    if type(height) not in (int,float) or not 2<=height<=8:raise ValueError('Room height must be 2–8 units')
    unconventional=settings.get('intentional_overlap',False)
    if type(unconventional) is not bool:raise ValueError('Invalid intentional-overlap setting')
    state.setdefault('translation',{})['architecture_settings']=dict(archetype=kind,clearance=clearance,room_height=height,intentional_overlap=unconventional)

def world(n,x,y,z):
    a=math.radians(n['rotation']['y']);c,s=math.cos(a),math.sin(a);p=n['position']
    return dict(x=p['x']+c*x+s*z,y=p['y']+y,z=p['z']-s*x+c*z)

def footprint(n,pad=0):
    a=math.radians(n['rotation']['y']);c,s=abs(math.cos(a)),abs(math.sin(a));d=n['dimensions'];w=c*d['width']+s*d['depth'];z=s*d['width']+c*d['depth'];p=n['position']
    return [p['x']-w/2-pad,p['z']-z/2-pad,p['x']+w/2+pad,p['z']+z/2+pad]

def overlaps(a,b,gap=0):return a[0]<b[2]+gap and a[2]>b[0]-gap and a[1]<b[3]+gap and a[3]>b[1]-gap

def same_level(a,b):return a['position']['y']<b['position']['y']+b['dimensions']['height'] and b['position']['y']<a['position']['y']+a['dimensions']['height']

def protected(n):return n.get('transform_locked') or n.get('manual_transform')

def box(identity,x,y,z,w,h,d,role='barrier',material='wall',**extra):
    return dict(geometry_id=identity,id=identity,x=x,y=y,z=z,w=w,h=h,d=d,role=role,material=material,origin='procedural-completion',**extra)

def split_wall(side,bounds,height,holes):
    # 与前端 wallCells 一样按洞口边界分格，生成真正空洞而非背景墙遮挡。
    x0,z0,x1,z1=bounds;lateral=side in ('east','west');lo,hi=(z0,z1) if lateral else (x0,x1)
    xs=sorted(set([lo,hi]+[max(lo,min(hi,v)) for h in holes for v in (h['u']-h['width']/2,h['u']+h['width']/2)]));ys=sorted(set([0,height]+[max(0,min(height,v)) for h in holes for v in (h['bottom'],h['bottom']+h['height'])]));result=[]
    for a,b in zip(xs,xs[1:]):
        for c,d in zip(ys,ys[1:]):
            if b-a<.005 or d-c<.005:continue
            u,y=(a+b)/2,(c+d)/2
            if any(abs(u-h['u'])<h['width']/2 and h['bottom']<y<h['bottom']+h['height'] for h in holes):continue
            x=(x1 if side=='east' else x0) if lateral else u;z=u if lateral else (z0 if side=='north' else z1)
            result.append(box(f'auth:boundary:{side}:{len(result)}',x,y,z,.18 if lateral else b-a,d-c,b-a if lateral else .18))
    return result

def sync(state):
    """编辑只更新已生成实例和手工支撑，不重新规划、不改变其他用户对象。"""
    t=state.get('translation',{});a=t.get('architectural_assembly')
    if not a:return None
    live={f['fragment_id']:f for f in (state.get('montage') or {}).get('fragments',[]) if not f['deleted']}
    for item in a['instances']:
        n=t['nodes'].get(item['instance_id']);item['active']=item['instance_id'] in live
        if n:item['node']=deepcopy(n)
    # 独立编辑的作者边界与支撑保持同一稳定几何 ID，绝不重复追加。
    overrides=t.get('assembly',{}).get('supports',{})
    for b in a['boxes']:
        override=overrides.get(b['id'])
        if override:
            b['disabled']=override.get('removed',False)
            if not b['disabled']:
                b.update(x=override['position']['x'],y=override['position']['y'],z=override['position']['z'],w=override['dimensions']['width'],h=override['dimensions']['height'],d=override['dimensions']['depth'],origin='user-authored-override')
    a['constraints']['edit_validation']=validate(a)
    a['geometry_hash']=fingerprint({'instances':a['instances'],'boxes':a['boxes'],'materials':a['materials']})
    return a

def validate(a):
    # 保守外包络用于布置检查；最终可通行性仍由同一真实体素碰撞器复核。
    errors=[];warnings=[];nodes=[i['node'] for i in a['instances'] if i.get('active',True) and i['node'].get('type')]
    solid=[n for n in nodes if n['type'] not in ('floor','window','door','doorway','arch','staircase') and n.get('placement_intent')!='Boundary']
    for k,n in enumerate(solid):
        for other in solid[:k]:
            if same_level(n,other) and overlaps(footprint(n),footprint(other)):
                text=f"{n['instance_id']} overlaps {other['instance_id']}; move or resize an instance (locks are preserved)"
                (warnings if a['parameters'].get('intentional_overlap') else errors).append(text)
    room=a['rooms'][0];bounds=[room['cx']-room['w']/2,room['cz']-room['d']/2,room['cx']+room['w']/2,room['cz']+room['d']/2]
    for n in solid:
        b=footprint(n)
        if b[0]<bounds[0]+.02 or b[2]>bounds[2]-.02 or b[1]<bounds[1]+.02 or b[3]>bounds[3]-.02:errors.append(n['instance_id']+': penetrates an enclosure wall; move inward or explicitly assign Boundary')
    for n in nodes:
        if abs(n['rotation']['x'])>.1 or abs(n['rotation']['z'])>.1:warnings.append(n['instance_id']+': tilted geometry is a conservative barrier, not a walkable slope')
    return dict(errors=errors,warnings=warnings)

def generate(state,revision=0):
    """由当前已生成的蒙太奇坐标生成封闭空间，保存所有推断及最小调整。"""
    t=state['translation'];settings=t.get('architecture_settings',{});configure(state,settings);settings=t['architecture_settings'];archetype,reason=suggest(state)
    if settings['archetype']!='auto':archetype=settings['archetype'];reason='Explicit user-authored archetype'
    fs=[f for f in (state.get('montage') or {}).get('fragments',[]) if not f['deleted']];items=[];unsupported=[];adjustments=[];conflicts=[]
    # 已确认的窗墙关系作为整体保留，不能单独缩放窗片而让作者墙留在原处。
    window_relations={r['from']:r['to'] for r in t.get('assembly',{}).get('relationships',{}).values() if r.get('enabled') and r['kind']=='window_in_wall'}
    for f in fs:
        n=t['nodes'].get(f['fragment_id'])
        if not f['assets'].get('mask') or not n or not n['type']:
            unsupported.append(dict(instance_id=f['fragment_id'],name=f['authored']['name'],reason='Segmentation pending' if not f['assets'].get('mask') else 'Assign a geometry rule'));continue
        # 比例转换只发生在显式生成时；手动和锁定坐标不被二次归一化。
        if not protected(n) and n['type']!='staircase' and n['instance_id'] not in window_relations:
            for v in n['position']:n['position'][v]=round(n['position'][v]*.65,5)
            for v in n['dimensions']:n['dimensions'][v]=round(n['dimensions'][v]*.65,5)
        items.append(dict(instance_id=f['fragment_id'],geometry_id='source:'+f['fragment_id'],source_id=f['source_scene_id'],fragment_id=n['library_fragment_id'],name=f['authored']['name'],origin='film-fragment/authored-geometry',provenance=deepcopy(f['source_derived']),node=n,active=True))
    if not items:raise ValueError('No supported confirmed fragments; assign rules in Translate first')
    nodes=[i['node'] for i in items];bounds=[footprint(n) for n in nodes];height=max(settings['room_height'],max(n['position']['y']+n['dimensions']['height']+.65 for n in nodes))
    stairs=[n for n in nodes if n['type']=='staircase'];stair_routes=[]
    for n in stairs:
        d=n['dimensions']['depth'];h=n['dimensions']['height'];w=n['dimensions']['width']
        # 紧凑装配边界来自实际梯段与落台；旧原型完整外围仍按原范围保存。
        half=max(4.1,w/2+.3);ends=(-17.6*d/6,9.5*d/6)
        if n.get('assembly_profile')=='compact':half=w/2+.6;ends=(-5*d/6-2.4,d/6+.8)
        points=[world(n,x,0,z) for x in (-half,half) for z in ends]
        bounds.append([min(p['x'] for p in points),min(p['z'] for p in points),max(p['x'] for p in points),max(p['z'] for p in points)]);height=max(height,n['position']['y']+h+(2.2 if n.get('assembly_profile')=='compact' else h+1.2))
        entry=world(n,0,0,d/6+.45);exit=world(n,0,h,-5*d/6-.12);landing=world(n,0,h,-5*d/6-1.2 if n.get('assembly_profile')=='compact' else -8.1*d/6)
        stair_routes.append(dict(id='route:stair:'+n['instance_id'],kind='stair',instance_id=n['instance_id'],entry=entry,exit=exit,landing=landing,origin='Confirmed stair plus approved 7875 procedural assembly'))
    # 工作空间采用更大的操作边带；未知/居住空间不擅自补充功能家具。
    pad=settings['clearance']+(.7 if archetype=='kitchen' else .5);raw=[min(b[0] for b in bounds)-pad,min(b[1] for b in bounds)-pad,max(b[2] for b in bounds)+pad,max(b[3] for b in bounds)+pad];cx=(raw[0]+raw[2])/2;cz=(raw[1]+raw[3])/2;w=max(5.2,raw[2]-raw[0]);d=max(5.4,raw[3]-raw[1]);bounds=[cx-w/2,cz-d/2,cx+w/2,cz+d/2];x0,z0,x1,z1=bounds
    if w>100 or d>100:raise ValueError('Architecture exceeds 100 units; reduce montage spread or manual dimensions')
    door_x=cx;door=dict(id='opening:entry',side='south',u=door_x,bottom=0,width=max(1.3,settings['clearance']+.5),height=2.15,origin='procedural-functional-entry',reason='Human-scale access; unseen doorway is an authored completion')
    holes={s:[] for s in ('north','south','east','west')};holes['south'].append(door)
    # 外墙依附、边界和窗口共享同一个墙系，方位不取决于电影名称。
    for item in items:
        n=item['node']
        if n['instance_id'] in window_relations:continue
        intent=n.get('placement_intent','Freestanding');n['placement_intent']=intent
        if n['type']=='wall' and intent=='Boundary' or n['type']=='window' or intent=='Wall-bound':
            if protected(n):adjustments.append(dict(instance_id=n['instance_id'],reason='Protected transform retained; automatic wall attachment skipped'));continue
            candidates=[('west',abs(n['position']['x']-x0)),('east',abs(n['position']['x']-x1)),('north',abs(n['position']['z']-z0))];side=min(candidates,key=lambda p:(p[1],p[0]))[0];before=deepcopy(n['position']);lateral=side in ('east','west');axis='z' if lateral else 'x';lo,hi=(z0,z1) if lateral else (x0,x1);width=n['dimensions']['width'];n['position'][axis]=max(lo+width/2+.3,min(hi-width/2-.3,n['position'][axis]));n['rotation'].update(x=0,y=90 if side=='west' else -90 if side=='east' else 0,z=0)
            embedded=n['type'] in ('wall','window');inset=0 if embedded else n['dimensions']['depth']/2+.24
            if lateral:n['position']['x']=x0+inset if side=='west' else x1-inset
            else:n['position']['z']=z0+inset
            n['boundary_side']=side
            if embedded:holes[side].append(dict(instance_id=n['instance_id'],u=n['position'][axis],bottom=n['position']['y'],width=width,height=n['dimensions']['height'],origin='source-informed-boundary',reason='Wall extent or window aperture from user category; thickness and placement authored'))
            adjustments.append(dict(instance_id=n['instance_id'],reason=intent+' attachment to '+side,before=before,after=deepcopy(n['position'])))
    # 全局检查所有家具，而非仅检查同墙家具；必要调整按最小欧氏位移排序。
    placed=[];route_half=settings['clearance']/2+.2;corridor=[cx-route_half,cz,cx+route_half,z1+.3]
    solid=[n for n in nodes if n['type'] not in ('floor','window','door','doorway','arch','staircase') and not (n['type']=='wall' and n.get('boundary_side'))]
    solid.sort(key=lambda n:(not bool(protected(n)),n.get('placement_intent')!='Wall-bound',n['instance_id']))
    for n in solid:
        original=deepcopy(n['position']);side=n.get('boundary_side');wallbound=n.get('placement_intent')=='Wall-bound' and side;axis='z' if side in ('east','west') else 'x'
        def valid():
            b=footprint(n,.08)
            return b[0]>=x0+.08 and b[2]<=x1-.08 and b[1]>=z0+.08 and b[3]<=z1-.08 and not overlaps(b,corridor) and not any(same_level(n,o) and overlaps(b,footprint(o,.08)) for o in placed)
        if not valid() and not protected(n) and not settings['intentional_overlap']:
            offsets=([(k*.18,0) for k in range(-40,41)] if wallbound else [(a*.2,b*.2) for a in range(-25,26) for b in range(-25,26)])
            offsets.sort(key=lambda v:(v[0]*v[0]+v[1]*v[1],v[0],v[1]))
            for a,b in offsets:
                n['position']=deepcopy(original)
                if wallbound:n['position'][axis]+=a
                else:n['position']['x']+=a;n['position']['z']+=b
                if valid():break
            else:n['position']=original
        if not valid():conflicts.append(n['instance_id']+': insufficient placement/route clearance; unlock, move, resize, or explicitly allow intentional overlap')
        if n['position']!=original:adjustments.append(dict(instance_id=n['instance_id'],reason='Minimum global furniture / circulation clearance',before=original,after=deepcopy(n['position'])))
        placed.append(n)
    boxes=[box('auth:floor',cx,-.15,cz,w+.18,.3,d+.18,'support','floor'),box('auth:ceiling',cx,height+.1,cz,w+.18,.2,d+.18,'barrier','ceiling'),box('auth:entry-threshold',door_x,-.15,z1+.5,1.7,.3,1.2,'support','floor')]
    for side in holes:boxes.extend(split_wall(side,bounds,height,holes[side]))
    # 仅保留确由用户创建的独立支撑；旧生成地板不与新共享地板重复。
    legacy=t.get('assembly',{});suppressed={}
    for sid,s in legacy.get('supports',{}).items():
        if s.get('removed') or s.get('generated_by')=='montage-plan-v1' and sid not in window_relations.values():continue
        if s.get('replaces'):suppressed.setdefault(s['replaces']['owner'],[]).append(s['replaces']['part'])
        if any(abs(s['rotation'].get(k,0))>.1 for k in ('x','y','z')):conflicts.append(sid+': rotated authored support requires manual clearance review')
        if sid in window_relations.values() and s['kind']=='wall':
            linked=[n for n in nodes if window_relations.get(n['instance_id'])==sid];lateral=abs(s['rotation']['y'])%180>45;axis='z' if lateral else 'x';u=s['position'][axis];v=s['position']['x' if lateral else 'z'];half=s['dimensions']['width']/2;bottom=s['position']['y']-s['dimensions']['height']/2
            linked_holes=[dict(u=n['position'][axis],bottom=n['position']['y']-bottom,width=n['dimensions']['width']+.08,height=n['dimensions']['height']+.08) for n in linked]
            local_bounds=[v,u-half,v,u+half] if lateral else [u-half,v,u+half,v];parts=split_wall('west' if lateral else 'north',local_bounds,s['dimensions']['height'],linked_holes)
            for k,b in enumerate(parts):b.update(id=sid+':cell:'+str(k),geometry_id=sid+':cell:'+str(k),y=b['y']+bottom,origin='relationship-required-completion');boxes.append(b)
            continue
        b=box(sid,s['position']['x'],s['position']['y'],s['position']['z'],s['dimensions']['width'],s['dimensions']['height'],s['dimensions']['depth'],'barrier' if s['kind']=='wall' else 'support','wall' if s['kind']=='wall' else 'floor',authored=True);previous=next((v for v in boxes if v['id']==sid),None)
        if previous:previous.update(b)
        else:boxes.append(b)
    bindings={}
    for role,kind in [('wall','wall'),('floor','floor')]:
        candidates=[i for i in items if i['node']['type']==kind];bindings[role]=dict(origin='confirmed-mask-pixels' if candidates else 'procedural-neutral',instance_id=candidates[0]['instance_id'] if candidates else None,assumption=None if candidates else 'No reviewed '+role+' pixels; neutral material, not asserted film evidence')
    bindings['ceiling']=dict(origin='procedural-neutral',instance_id=None,assumption='Unseen ceiling material is authored')
    # 明示连接转换成路线要求；不从图像叠放推断建筑连通。
    connections=deepcopy((state.get('montage') or {}).get('connections',[]));routes=[dict(id='route:entry',kind='entry',points=[dict(x=cx,y=0,z=z1-.8),dict(x=cx,y=0,z=z1+.5)],origin='functional-entry')]
    lookup={i['instance_id']:i for i in items}
    for e in connections:
        if e.get('enabled',True) and e.get('kind')=='passage' and e.get('from') in lookup and e.get('to') in lookup:
            # 路线端点靠近物件前方，绝不要求玩家走入家具实体。
            endpoints=[]
            for key in ('from','to'):
                n=lookup[e[key]]['node'];endpoints.append(world(n,0,0,n['dimensions']['depth']/2+.5))
            routes.append(dict(id='route:connection:'+e['id'],kind='passage',points=endpoints,origin='explicit-montage-connection'))
    a=dict(schema=SCHEMA,assembly_id=state.get('translation',{}).get('architectural_assembly',{}).get('assembly_id','architecture:'+fingerprint(sorted(i['instance_id'] for i in items))[:20]),version=1,source_revision=revision,source_signature=fingerprint(state.get('translation',{}).get('generation',{}).get('compose_snapshot')),archetype=archetype,archetype_reason=reason,parameters=deepcopy(settings),instances=deepcopy(items),unsupported=unsupported,boxes=boxes,rooms=[dict(id='enclosure',cx=cx,cz=cz,w=w,d=d,height=height,title={'kitchen':'Work / kitchen space','domestic':'Domestic interior','vertical':'Vertical circulation','custom':'Custom cinematic space'}[archetype])],openings=holes,materials=bindings,connections=connections,relationships=deepcopy(legacy.get('relationships',{})),suppressed_stair_parts=suppressed,route_requirements=routes,stairs=stair_routes,spawn_hint=dict(x=cx,y=0,z=z1-.8,grounded=True,vy=0),adjustments=adjustments,constraints=dict(generation_conflicts=conflicts),assumptions=['Enclosure, depth, unseen walls/ceiling and entry are authored completion, not a recovered film set.','No decorative furniture, gallery or stairs are added without source/relationship requirements.'])
    t['architectural_assembly']=a;sync(state);return a

def validate_persisted(a,state):
    """JSON 回载只接受有界几何和当前项目身份，不接受任意路径或非有限尺寸。"""
    if not isinstance(a,dict) or a.get('schema')!=SCHEMA or not isinstance(a.get('assembly_id'),str):raise ValueError('Invalid architectural assembly schema')
    known={f['fragment_id']:f for f in (state.get('montage') or {}).get('fragments',[])}
    if not isinstance(a.get('instances'),list) or len(a['instances'])>400:raise ValueError('Invalid architectural source list')
    ids=[i.get('instance_id') for i in a['instances']]
    if len(set(ids))!=len(ids) or any(i not in known for i in ids):raise ValueError('Unknown/duplicate architectural source')
    boxes=a.get('boxes')
    if not isinstance(boxes,list) or len(boxes)>5000:raise ValueError('Invalid architectural completion list')
    seen=set()
    for b in boxes:
        if not isinstance(b,dict) or not isinstance(b.get('id'),str) or b['id'] in seen:raise ValueError('Invalid/duplicate geometry ID')
        seen.add(b['id'])
        for k in ('x','y','z','w','h','d'):
            v=b.get(k)
            if type(v) not in (float,int) or not math.isfinite(v) or not ((0<v<=200) if k in ('w','h','d') else (-250<=v<=250)):raise ValueError('Invalid architecture '+k)
        if b.get('role') not in ('support','barrier') or b.get('material') not in ('floor','wall','ceiling','edge'):raise ValueError('Invalid architectural material/role')
    if not isinstance(a.get('rooms'),list) or not a['rooms'] or len(a['rooms'])>32:raise ValueError('Invalid architectural boundary')
    for room in a['rooms']:
        for k in ('cx','cz','w','d','height'):
            v=room.get(k)
            if type(v) not in (float,int) or not math.isfinite(v) or abs(v)>250 or k in ('w','d','height') and v<=0:raise ValueError('Invalid enclosure extent')
    return a
