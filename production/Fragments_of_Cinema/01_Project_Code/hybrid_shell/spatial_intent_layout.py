"""临时自适应空间：尺寸来自真实构件与角色尺度，模型只选择有界策略。"""
from copy import deepcopy
import math
import architectural_engine as engine
import assembly

POLICY={'enclosure':['compact','balanced','spacious','retain'],'density':['high','medium','low'],'grouping':['tight','balanced','loose'],'circulation':['standard','generous'],'zoning':['separate_stair_bay','open_reception','retain'],'furniture_scale':['preserve']}

# 新字段可缺省，旧的已接受记录继续按原有尺度/密度策略回放。
OPTIONAL_POLICY={'axis':['none','central'],'stair_placement':['side','central','preserve']}

def validate_policy(policy):
    if not isinstance(policy,dict) or not set(POLICY).issubset(policy) or not set(policy).issubset(set(POLICY)|set(OPTIONAL_POLICY)) or any(policy[k] not in choices for k,choices in POLICY.items()):raise ValueError('Invalid spatial policy')
    if any(k in policy and policy[k] not in v for k,v in OPTIONAL_POLICY.items()):raise ValueError('Invalid axis or stair policy')

def build(canvas,meaning,player):
    validate_policy(meaning['spatial_policy']);p=meaning['spatial_policy'];state=deepcopy(canvas['state']);old=deepcopy(state);a=state['translation']['architectural_assembly'];ids={f['fragment_id'] for f in state['montage']['fragments'] if not f['deleted']};nodes={k:n for k,n in state['translation']['nodes'].items() if k in ids};stairs=[n for n in nodes.values() if n['type']=='staircase'];seats=[n for n in nodes.values() if n['type'] in ('chair','sofa')]
    if not seats or len(stairs)!=1:return None
    # 不膨胀电影物件。超出人工比例范围时明确要求复核，而非掩饰成自动标定。
    ratios=[];limits={'chair':(.5,1.5),'sofa':(.45,1.25),'side_table':(.3,1.1),'cabinet':(.7,2.8)}
    for n in nodes.values():
        if n['type'] in limits:
            ratio=n['dimensions']['height']/player['height'];lo,hi=limits[n['type']];ratios.append({'instance_id':n['instance_id'],'category':n['type'],'height_to_player':round(ratio,3),'within_authored_range':lo<=ratio<=hi})
    if any(not q['within_authored_range'] for q in ratios):raise ValueError('Furniture proportions need human review; original geometry was not resized')
    factor={'compact':1,'balanced':1.2,'spacious':1.5,'retain':1}[p['enclosure']];density={'high':.95,'medium':1,'low':1.08}[p['density']];gap=player['height']*{'tight':.5,'balanced':.8,'loose':1.2}[p['grouping']];clear=player['height']*(1.1 if p['circulation']=='standard' else 1.7)
    stair=stairs[0];sd=stair['dimensions'];sofa=next((n for n in seats if n['type']=='sofa'),seats[0]);chair=next((n for n in seats if n['type']=='chair'),sofa);table=next((n for n in nodes.values() if n['type']=='side_table'),None);trees=[n for n in nodes.values() if n['type']=='christmas_tree'];cabinets=[n for n in nodes.values() if n['type']=='cabinet']
    group_w=sofa['dimensions']['width']+chair['dimensions']['depth']+(table['dimensions']['width'] if table else .3)+3*gap
    back_strip=max([n['dimensions']['depth'] for n in trees]+[1.2]);living_w=max(group_w+clear,6*player['height'])*factor*density;living_d=max(sofa['dimensions']['depth']+gap+chair['dimensions']['width']+clear+back_strip+.6,6*player['height'])*factor
    bay_w=sd['width']+1.1*clear;landing=next((s for s in state['translation']['assembly']['supports'].values() if not s.get('removed') and s.get('replaces',{}).get('owner')==stair['instance_id']),None);landing_d=landing['dimensions']['depth'] if landing else 2.4
    bay_d=sd['depth']+landing_d+clear+1.2;separate=p['zoning']=='separate_stair_bay'
    # 中轴是几何约束，不再被侧梯分区固定位置覆盖；旧记录的 alignment 也可生效。
    relations=meaning['constraints'];stair_id=stair['instance_id'];explicit=p.get('stair_placement');axis_requested=p.get('axis')=='central' or any(c['relation'] in ('alignment','symmetry') and stair_id in c['subjects'] for c in relations)
    central=explicit=='central' or (explicit is None and axis_requested)
    if explicit=='side':central=False
    zoning_conflict=central and separate
    if central:separate=False
    warnings=[]
    depth=max(bay_d,living_d);width=living_w+bay_w;source_room=a['rooms'][0];cx=source_room['cx'];front=source_room['cz']+source_room['d']/2;x0=cx-width/2;split=x0+living_w;x1=cx+width/2;z0=front-depth
    # retain 只保留房间尺度，不能跳过中轴、朝向或分组关系的执行。
    if p['enclosure']=='retain':
        width=source_room['w'];depth=source_room['d'];living_w=width-bay_w;living_d=depth;bay_d=depth;x0=cx-width/2;x1=cx+width/2;split=x0+living_w;z0=front-depth
        if living_w<3*player['height']:raise ValueError('Retained enclosure has insufficient seating/circulation width; choose a larger enclosure policy')
    if not (4<=width<=35 and 4<=depth<=40):raise ValueError('Requested enclosure exceeds prototype bounds')
    # 树和高柜决定起居区最小净高；梯段与落台保持独立的上层净空。
    living_h=max(player['height']*2.6,max(n['dimensions']['height'] for n in nodes.values() if n is not stair)+.35);bay_h=max(sd['height']+2*player['height'],living_h);height=bay_h
    if p['enclosure']=='retain':living_h=bay_h=height=source_room['height']
    def place(n,x,z,yaw=0):
        if engine.protected(n):
            if abs(n['position']['x']-x)>.02 or abs(n['position']['z']-z)>.02 or abs(n['rotation']['y']-yaw)>.02:warnings.append(n['instance_id']+': requested placement blocked by protected transform')
            return
        n['position'].update(x=round(x,5),z=round(z,5));n['rotation'].update(x=0,y=yaw,z=0)
    stair_z=front-clear-.6-sd['depth']/6;place(stair,split+bay_w/2,stair_z)
    social=(x0+living_w*.5,front-clear-chair['dimensions']['width']/2-.2)
    sofa_z=social[1]-sofa['dimensions']['depth']/2-gap;place(sofa,social[0],sofa_z,0)
    other_seats=[n for n in seats if n is not sofa]
    for index,n in enumerate(other_seats):
        side=-1 if index%2==0 else 1;x=social[0]+side*(sofa['dimensions']['width']/2+n['dimensions']['depth']/2+gap/2);z=social[1]+(index//2)*(n['dimensions']['width']+gap)
        place(n,x,z,90 if side<0 else -90)
    if table:place(table,social[0]-sofa['dimensions']['width']/2-chair['dimensions']['depth']/2-gap/2,social[1]-chair['dimensions']['width']/2-table['dimensions']['depth']/2-gap*.45)
    for index,n in enumerate(cabinets):place(n,x0+n['dimensions']['depth']/2+.3,front-living_d+n['dimensions']['width']/2+.3+index*(n['dimensions']['width']+.3),90)
    for index,n in enumerate(trees):place(n,split-n['dimensions']['width']/2-.4,front-living_d+n['dimensions']['depth']/2+.3+index*(n['dimensions']['depth']+.3))
    if central:
        # 根据真实梯宽与通行净距划出左右家具区；不复制物件来伪造镜像对称。
        place(stair,cx,stair_z)
        left_center=(x0+.3+cx-sd['width']/2-clear)/2;right_center=(cx+sd['width']/2+clear+x1-.3)/2
        for index,n in enumerate(seats):
            left=index%2==0;place(n,left_center if left else right_center,front-clear-n['dimensions']['width']/2-.35-index//2*(n['dimensions']['width']+gap),90 if left else -90)
        if table:
            adjacent=seats[1] if len(seats)>1 else seats[0]
            place(table,right_center,adjacent['position']['z']-adjacent['dimensions']['width']/2-table['dimensions']['depth']/2-gap)
        for index,n in enumerate(cabinets):place(n,x0+n['dimensions']['depth']/2+.3,z0+n['dimensions']['width']/2+.6+index*(n['dimensions']['width']+.3),90)
        for index,n in enumerate(trees):place(n,x1-n['dimensions']['width']/2-.4,z0+n['dimensions']['depth']/2+.6+index*(n['dimensions']['depth']+.3))
        social=(cx,front-.8)
    if explicit=='preserve' and not engine.protected(stair):
        stair['position']=deepcopy(old['translation']['nodes'][stair_id]['position']);stair['rotation']=deepcopy(old['translation']['nodes'][stair_id]['rotation'])
    # 真实落台随原有关系对齐；不改变电影源几何、梯段尺寸或手工支撑。
    if landing and not engine.protected(stair):
        relation=next(k for k,r in state['translation']['assembly']['relationships'].items() if r['kind']=='stair_to_landing' and r['from']==stair['instance_id'])
        if engine.protected(landing):warnings.append(landing['support_id']+': locked/manual landing retained; requested stair connection must pass collision validation')
        else:assembly.align(state,relation)
    a=engine.sync(state);original_boxes=deepcopy(a['boxes']);a['boxes']=[b for b in original_boxes if not (b['id'] in ('auth:floor','auth:ceiling','auth:entry-threshold') or b['id'].startswith('auth:boundary:') or b.get('origin')=='temporary-intent-authored-enclosure')]
    # 保留用户手动围护覆盖；收紧新围护可能与其冲突，此时验证拒绝提案。
    a['boxes'] += [b for b in original_boxes if b.get('origin')=='user-authored-override' and b not in a['boxes']]
    def box(identity,x,y,z,w,h,d,role='barrier',material='wall'):a['boxes'].append({**engine.box(identity,x,y,z,w,h,d,role,material),'origin':'temporary-intent-authored-enclosure'})
    def walls(side,bounds,h,holes=(),suffix=''):
        for b in engine.split_wall(side,bounds,h,list(holes)):b['id']='intent:'+suffix+b['id'];b['geometry_id']=b['id'];b['origin']='temporary-intent-authored-enclosure';a['boxes'].append(b)
    living_north=front-living_d;living_bounds=[x0,living_north,split,front];bay_bounds=[split,front-bay_d,x1,front]
    doorway_x=cx if central else social[0];entry={'u':doorway_x,'bottom':0,'width':max(1.3,clear),'height':2.15};door_z=stair['position']['z']+sd['depth']/6+.45
    if separate:
        box('intent:floor:living',(x0+split)/2,-.15,(living_north+front)/2,living_w,.3,living_d,'support','floor');box('intent:floor:stair',(split+x1)/2,-.15,front-bay_d/2,bay_w,.3,bay_d,'support','floor')
        box('intent:ceiling:living',(x0+split)/2,living_h+.1,(living_north+front)/2,living_w,.2,living_d,'barrier','ceiling');box('intent:ceiling:stair',(split+x1)/2,bay_h+.1,front-bay_d/2,bay_w,.2,bay_d,'barrier','ceiling')
        for side in ('west','north'):walls(side,living_bounds,living_h,suffix='living:')
        walls('south',living_bounds,living_h,[entry],suffix='living:');walls('east',bay_bounds,bay_h,suffix='stair:');walls('north',bay_bounds,bay_h,suffix='stair:');walls('south',bay_bounds,bay_h,suffix='stair:')
        # 共墙开口采用同一分格函数，楼板在门下连续，不用照片遮挡假门。
        walls('west',bay_bounds,bay_h,[{'u':door_z,'bottom':0,'width':max(1.3,clear),'height':2.15}],suffix='partition:')
    else:
        bounds=[x0,z0,x1,front];box('intent:floor:open',cx,-.15,(z0+front)/2,width,.3,depth,'support','floor');box('intent:ceiling:open',cx,height+.1,(z0+front)/2,width,.2,depth,'barrier','ceiling')
        for side in ('west','north','east'):walls(side,bounds,height,suffix='open:')
        walls('south',bounds,height,[entry],suffix='open:')
    box('intent:threshold',doorway_x,-.15,front+.45,max(1.5,clear+.2),.3,1,'support','floor')
    # 临时开口元数据随新围护整体替换，避免沿用旧入口。
    a['openings']=[{'id':'intent:entry','side':'south','x':doorway_x,'z':front,'width':entry['width'],'height':entry['height'],'origin':'temporary-intent-authored-enclosure'}]+([{'id':'intent:stair-access','side':'partition','x':split,'z':door_z,'width':max(1.3,clear),'height':2.15,'origin':'temporary-intent-authored-enclosure'}] if separate else [])
    a['rooms']=[{'id':'enclosure','cx':cx,'cz':(z0+front)/2,'w':width,'d':depth,'height':height,'title':'Temporary intent enclosure'}];a['functional_zones']=[{'name':'Living / reception','bounds':living_bounds,'clear_height':living_h if separate else height},{'name':'Stair circulation','bounds':bay_bounds,'clear_height':bay_h}]
    if central:
        # 中轴提案的分区元数据同步真实布局，不能仍标为右侧梯间。
        axis_left=cx-sd['width']/2-clear;axis_right=cx+sd['width']/2+clear
        a['functional_zones']=[{'name':'Central architectural axis','bounds':[axis_left,z0,axis_right,front],'clear_height':height},{'name':'West furniture zone','bounds':[x0,z0,axis_left,front],'clear_height':height},{'name':'East furniture zone','bounds':[axis_right,z0,x1,front],'clear_height':height}]
    # 老的入口位置不再沿用；保留独立的临时检验路线，不改原连接图。
    a['spawn_hint']={'x':doorway_x,'y':0,'z':front-.8,'grounded':True,'vy':0};a['route_requirements']=[{'id':'intent:entry','kind':'intent-check','points':[{'x':doorway_x,'y':0,'z':front+.45}]},{'id':'intent:social','kind':'intent-check','points':[{'x':social[0],'y':0,'z':social[1]}]}]
    for route in a['stairs']:
        n=nodes[route['instance_id']];d=n['dimensions']['depth'];h=n['dimensions']['height'];route['entry']=engine.world(n,0,0,d/6+.45);route['exit']=engine.world(n,0,h,-5*d/6-.12)
        target=next(s for s in state['translation']['assembly']['supports'].values() if s.get('replaces',{}).get('owner')==n['instance_id'] and not s.get('removed'));route['landing']={**target['position'],'y':n['position']['y']+h}
    errors=engine.validate(a)
    for n in nodes.values():
        if engine.protected(old['translation']['nodes'][n['instance_id']]):
            for key in ('position','rotation','dimensions'):assert n[key]==old['translation']['nodes'][n['instance_id']][key]
        assert n['dimensions']==old['translation']['nodes'][n['instance_id']]['dimensions']
        # 额外的墙体净距校验包括梯段；角色通行仍由原有精确碰撞器复核。
        if n['type']!='staircase' and separate:
            b=engine.footprint(n);lb=living_bounds
            if b[0]<lb[0]+.1 or b[2]>lb[2]-.1 or b[1]<lb[1]+.1 or b[3]>lb[3]-.1:errors['errors'].append(n['instance_id']+': outside functional living zone; preserve locks and revise intent')
    a['constraints']={'generation_conflicts':[],'edit_validation':errors};a['geometry_hash']=engine.fingerprint({'instances':a['instances'],'boxes':a['boxes'],'materials':a['materials']})
    audit=constraint_audit(meaning,nodes,old['translation']['nodes'],a,central,separate,clear,warnings)
    if landing and engine.protected(landing):audit.append({'constraint':'landing alignment','status':'partial','reason':'Protected landing transform retained; continuous access is checked by the actual collision controller.'})
    if zoning_conflict:audit.append({'constraint':'zoning','status':'partial','reason':'An isolated side stair bay conflicts with the requested central stair; an open enclosure was used explicitly.'})
    furniture_area=sum(n['dimensions']['width']*n['dimensions']['depth'] for n in nodes.values() if n['type']!='staircase');area=living_w*living_d+bay_w*bay_d if separate else width*depth
    return {'assembly_state':deepcopy(state['translation']['assembly']),'assembly':a,'changes':[{'instance_id':k,'before':old['translation']['nodes'][k]['position'],'after':n['position']} for k,n in nodes.items() if n['position']!=old['translation']['nodes'][k]['position'] or n['rotation']!=old['translation']['nodes'][k]['rotation']],'support_changes':[{'support_id':b['id'],'action':'temporary enclosure replacement'} for b in a['boxes'] if b.get('origin')=='temporary-intent-authored-enclosure'],'checks':a['constraints'],'warnings':warnings,'constraint_results':audit,'applied':['Source object dimensions retained','Model-selected '+p['enclosure']+' enclosure and '+p['density']+' density','Independent living / stair zones' if separate else 'Open reception enclosure','Existing wall-splitting, landing alignment and collision functions reused'],'origin':'Deterministic temporary enclosure; no production writes','spatial_metrics':{'floor_area':round(area,2),'bounding_width':round(width,2),'bounding_depth':round(depth,2),'living_zone_area':round(living_w*living_d,2),'furniture_coverage_in_living_zone':round(furniture_area/(living_w*living_d),3),'living_clear_height':round(living_h if separate else height,2),'stair_clear_height':round(bay_h,2),'circulation_width':round(clear,2),'source_furniture_scale_changed':False,'human_scale_checks':ratios}}


def constraint_audit(meaning,nodes,original,a,central,separate,clear,warnings):
    """逐项记录实际执行与限制，不能把模型宣言当成几何成功。"""
    room=a['rooms'][0];report=[]
    def record(c,status,reason):report.append({'constraint':c['relation'],'subjects':c['subjects'],'status':status,'reason':reason})
    for c in meaning['constraints']:
        selected=[nodes[k] for k in c['subjects']];locked=[n for n in selected if engine.protected(original[n['instance_id']])];r=c['relation']
        if r=='clear_circulation':record(c,'pending_navigation','Entry, social area and stair/landing require the reused collision-route validator.');continue
        if locked:record(c,'partial','Protected transforms retained; requested changes were not applied to '+', '.join(n['instance_id'] for n in locked));continue
        if r=='alignment':
            stairs=[n for n in selected if n['type']=='staircase'];ok=bool(stairs) and all(abs(n['position']['x']-room['cx'])<.02 and abs(n['rotation']['y'])<.02 for n in stairs)
            record(c,'fulfilled' if ok else 'unfulfilled','Staircase is on the enclosure/entrance axis.' if ok else 'Requested central axis conflicts with side/preserved placement, locks or unsupported subjects.')
        elif r=='symmetry':
            ok=central and any(n['type']=='staircase' for n in selected)
            record(c,'partial' if ok else 'unfulfilled','Enclosure, entrance and staircase share a symmetric axis; the unequal existing furniture inventory cannot form an exact mirrored set without new objects.' if ok else 'No feasible symmetric architectural axis for these subjects; no objects duplicated.')
        elif r=='clustering':record(c,'partial' if central else 'fulfilled','Seating is split into perimeter groups to preserve the central circulation axis.' if central else 'Existing seating and side table form a dimension-driven social group.')
        elif r=='facing':
            extras=[n for n in selected if n['type'] not in ('chair','sofa')]
            record(c,'partial' if extras else 'fulfilled',('Only seating has interpersonal facing semantics; side tables/storage retain functional orientations. ' if extras else '')+('Seating faces the social area.' if not central else 'Seating on opposite sides faces the central arrival axis.'))
        elif r=='wall_adjacency':
            missed=[n for n in selected if n['type']=='staircase' and central]
            record(c,'partial' if missed else 'fulfilled','Storage is wall-adjacent, but central staircase placement overrides incompatible wall adjacency.' if missed else 'Cabinet/stair placed along the enclosure perimeter.')
        elif r=='focal_point':record(c,'fulfilled' if central else 'partial','Staircase anchors the central arrival axis.' if central else 'Existing stair retained as a landmark; a central focal composition was not requested.')
        else:record(c,'unfulfilled','This relationship has no adaptive adapter for the selected inventory; no silent approximation.')
    if not any(c['relation']=='clear_circulation' for c in meaning['constraints']):report.append({'constraint':'clear_circulation','status':'pending_navigation','reason':'Mandatory actual collision-route check, independently of model relation selection.'})
    policy=meaning['spatial_policy'];report.append({'constraint':'enclosure/grouping','status':'fulfilled','reason':'Applied '+policy['enclosure']+' enclosure, '+policy['density']+' density and '+policy['grouping']+' grouping; all source dimensions unchanged.'})
    if policy.get('axis')=='central' or policy.get('stair_placement')=='central':
        stair=next(n for n in nodes.values() if n['type']=='staircase');ok=abs(stair['position']['x']-room['cx'])<.02 and abs(stair['rotation']['y'])<.02
        report.append({'constraint':'central staircase placement','status':'fulfilled' if ok else 'unfulfilled','reason':'Actual stair x equals the enclosure and entry axis.' if ok else 'The requested axis was not reached: a protected transform or conflicting side/preserve placement policy was retained.'})
    return report
