"""只读空间意图实验：模型只选择受限关系，坐标由确定性规划器产生。"""
from pathlib import Path
from copy import deepcopy
import json,sys,hashlib,urllib.request,math,argparse,time
HERE=Path(__file__).resolve().parent
ROOT=Path('/Users/wudi/Desktop/skills/Fragments_of_Cinema');ENGINE=ROOT/'01_Project_Code/hybrid_shell'
sys.path.insert(0,str(ENGINE))
import architectural_engine as architecture,assembly
PROJECT=ROOT/'05_Exports/Hybrid_Projects/b2eeb85d-33f5-4853-80e3-51bf0d5539a5/project.json'
RELATIONS=['alignment','symmetry','repetition','clustering','facing','wall_adjacency','focal_point','clear_circulation']
INTENTS={'Space 1':'An intimate living room with furniture clustered around a social area and the staircase along one side.','Space 2':'A monumental ceremonial staircase with a strong central axis and a generous landing.','Space 3':'Symmetrical rows of columns framing a central passage towards an arch.'}

def get(path):
    with urllib.request.urlopen('http://127.0.0.1:8890'+path,timeout=120) as r:return json.load(r)

def context(canvas,intent=None):
    m=canvas['state']['montage'];nodes=canvas['state']['translation']['nodes']
    return {'schema_version':'intent-membership/3','enclosure':canvas['state']['translation']['architectural_assembly']['rooms'][0],'player':{'height':1.1,'radius':.18,'step':.42},'canvas_id':canvas['canvas_id'],'title':canvas['title'],'intent':intent if intent is not None else INTENTS.get(canvas['title'],'Preserve existing spatial relationships'),'instances':[{'instance_id':f['fragment_id'],'source_id':f['source_scene_id'],'name':f['authored']['name'],'category':nodes[f['fragment_id']]['type'],'dimensions':nodes[f['fragment_id']]['dimensions'],'montage':{k:f[k] for k in ['position','scale','rotation']},'saved_3d_position':nodes[f['fragment_id']]['position'],'locked':bool(nodes[f['fragment_id']].get('transform_locked') or nodes[f['fragment_id']].get('manual_transform'))} for f in m['fragments'] if not f['deleted']]}

def schema(ctx):
    # 每种关系绑定可处理的类别 ID，避免小模型把拱或柜误当成柱列/座椅。
    items=ctx['instances'];all_ids=[i['instance_id'] for i in items];allowed={'symmetry':{'column','staircase'},'repetition':{'column'},'clustering':{'chair','sofa','side_table'},'wall_adjacency':{'staircase','cabinet'},'facing':{'chair','sofa','side_table','cabinet'},'focal_point':{'arch','staircase'},'alignment':{'staircase','column'},'clear_circulation':{i['category'] for i in items}}
    alternatives=[]
    for relation in RELATIONS:
        ids=[i['instance_id'] for i in items if i['category'] in allowed[relation]]
        if not ids:continue
        targets=[i['instance_id'] for i in items if i['category']=='arch'] if relation in ('symmetry','repetition') else []
        target={'type':'string','enum':targets} if targets else {'type':'null'}
        alternatives.append({'type':'object','additionalProperties':False,'required':['relation','subjects','target'],'properties':{'relation':{'type':'string','enum':[relation]},'subjects':{'type':'object','additionalProperties':False,'required':ids,'properties':{identity:{'type':'boolean'} for identity in ids}},'target':target}})
    from adaptive import POLICY,OPTIONAL_POLICY
    POLICY={**POLICY,**OPTIONAL_POLICY}
    return {'type':'object','additionalProperties':False,'required':['summary','constraints','spatial_policy'],'properties':{'spatial_policy':{'type':'object','additionalProperties':False,'required':list(POLICY),'properties':{k:{'type':'string','enum':v} for k,v in POLICY.items()}},'summary':{'type':'string','maxLength':240},'constraints':{'type':'array','minItems':1,'maxItems':4,'items':{'oneOf':alternatives}}}}

def validate(value,ctx):
    # 再次校验所有身份和字段，拒绝代码、坐标及越权引用；不执行任何模型文本。
    if not isinstance(value,dict) or set(value) not in ({'summary','constraints'},{'summary','constraints','spatial_policy'}) or not isinstance(value['summary'],str) or len(value['summary'])>240:raise ValueError('Invalid intent envelope')
    if 'spatial_policy' in value:
        from adaptive import validate_policy
        validate_policy(value['spatial_policy'])
    ids={i['instance_id'] for i in ctx['instances']};cs=value['constraints']
    if not isinstance(cs,list) or not 1<=len(cs)<=12:raise ValueError('Invalid constraint count')
    for c in cs:
        if not isinstance(c,dict) or set(c)!={'relation','subjects','target'} or c['relation'] not in RELATIONS:raise ValueError('Unknown relation or unsupported fields')
        subs=c['subjects']
        if not isinstance(subs,list) or not subs or any(not isinstance(i,str) or i not in ids for i in subs) or len(subs)!=len(set(subs)):raise ValueError('Invalid canvas instance references')
        if c['target'] is not None and (not isinstance(c['target'],str) or c['target'] not in ids):raise ValueError('Invalid target')
    return value

def semantic_errors(value,ctx):
    kinds={i['instance_id']:i['category'] for i in ctx['instances']};errors=[]
    allowed={'symmetry':{'column','staircase'},'repetition':{'column'},'clustering':{'chair','sofa','side_table'},'wall_adjacency':{'staircase','cabinet'},'facing':{'chair','sofa','side_table','cabinet'},'focal_point':{'arch','staircase'}}
    for c in value['constraints']:
        relation=c['relation'];bad=[kinds[k] for k in c['subjects'] if relation in allowed and kinds[k] not in allowed[relation]]
        if bad:errors.append(relation+': unsupported subject categories '+str(bad))
        if c['target'] in c['subjects']:errors.append(relation+': target must not be a subject; use null for a central axis')
        if relation in ('clustering','wall_adjacency','focal_point','clear_circulation') and c['target'] is not None:errors.append(relation+': use null for implicit social center, enclosure wall, focal designation or clearance')
    return errors

def decode(raw,ctx):
    # 固定 ID 布尔槽避免抄写 UUID 出错；只把 true 转成主体集合，不推断新关系。
    value=json.loads(raw)
    for c in value.get('constraints',[]):
        if not isinstance(c.get('subjects'),dict):raise ValueError('Expected fixed-ID membership object')
        alternatives=schema(ctx)['properties']['constraints']['items']['oneOf'];branch=next((a for a in alternatives if c.get('relation') in a['properties']['relation']['enum']),None)
        if branch is None or set(c['subjects'])!=set(branch['properties']['subjects']['properties']):raise ValueError('Membership keys must match this relation and canvas')
        if any(type(v) is not bool for v in c['subjects'].values()):raise ValueError('Membership must be Boolean')
        c['subjects']=[k for k,v in c['subjects'].items() if v]
    return validate(value,ctx)

def interpret(ctx,model,fresh=False):
    started=time.monotonic()
    # schema 限制格式；第二层验证身份、类别和关系，不相信模型语义或坐标。
    # 抽象意图先按建筑特征解释，再映射到支持的策略；不把首个枚举当默认答案。
    instructions="""You are an architectural intent interpreter using only the supplied real inventory. Infer actionable spatial qualities even when the user's intention is short or abstract. Relational domestic spaces favour close social grouping and bounded enclosure; civic/ritual grandeur favours a legible central axis, open generous circulation and a prominent existing architectural focal element. These are interpretations, not metric reconstructions. Respect explicit contrary instructions. Do not blindly reuse any prior proposal: this is an independent request.
Return only the constrained JSON. Choose enclosure, density, grouping, circulation and zoning to match the intention, not enum order. Central staircase placement requires an open enclosure, not a separate side stair bay. Choose axis none/central and stair_placement side/central/preserve explicitly. A protected stair may not move: retain it and let validation report the constraint conflict. Preserve furniture_scale. Do not invent symmetrical copies of unequal furniture: symmetry can mean enclosure/entrance/stair axis, and exact furniture symmetry must be reported as limited.
Use semantic categories rather than misleading names. Relations: alignment and symmetry can select an existing staircase for a central longitudinal axis; columns can form rows with an existing arch target. Clustering selects available seating and side tables; facing selects seating; wall_adjacency selects cabinet and only a side staircase. Focal_point selects a staircase or arch. clear_circulation is always validated. Subjects are fixed actual-ID Boolean slots, true only for relevant instances. Target is null except for an actual arch in column relations. Never target a subject. Do not emit arbitrary coordinates, code, new objects or dimensions. Return up to four useful supported relations; do not pad with unrelated constraints. The complete context below contains the current request, dimensions, enclosure, player and locks."""
    # 先用小 schema 理解空间性格，再绑定真实实例，避免大量 UUID 掩盖抽象语义。
    policy_schema=schema(ctx)['properties']['spatial_policy']
    # 中轴梯与侧梯分区互斥，schema 只排除建筑上自相矛盾的组合。
    variants=[]
    for placement in (('side','central','preserve') if any(i['locked'] for i in ctx['instances']) else ('side','central')):
        variant=deepcopy(policy_schema);variant['properties']['stair_placement']['enum']=[placement]
        if placement=='central':variant['properties']['zoning']['enum']=['open_reception'];variant['properties']['axis']['enum']=['central']
        elif placement=='side':variant['properties']['axis']['enum']=['none']
        variants.append(variant)
    policy_schema={'oneOf':variants}
    brief_schema={'type':'object','additionalProperties':False,'required':['rationale','spatial_policy'],'properties':{'rationale':{'type':'string','maxLength':400},'spatial_policy':policy_schema}}
    brief_request={'model':model,'stream':False,'think':False,'format':brief_schema,'options':{'temperature':0,'seed':42,'num_ctx':8192,'num_predict':700},'messages':[{'role':'system','content':"Interpret spatial intention, not object style. Infer physical consequences from abstract architectural language using only this inventory. Intimacy is close interpersonal distance, tighter grouping, compact enclosure and controlled zoning; monumentality is a generous architectural volume, formal central axis and clear approach to a real focal element such as the available staircase. Symmetry concerns architectural organization; never invent matching furniture. These are general architectural meanings: obey any explicit contrary placement instruction. The user's intention is the primary evidence. Do not invent requirements or fictional rules. Central placement is for axial/formal intent, not an automatic property of every staircase. Unlocked stairs can be repositioned; preserve placement only when locked; unlocked stairs are available for side or central placement. Do not let the existing enclosure or enum ordering become the answer. An open reception and central staircase are compatible; a side stair bay and central staircase are not. Preserve object dimensions and locks. Choose each bounded spatial policy deliberately and explain how the requested character maps to it. furniture_scale must preserve. No coordinates or code."},{'role':'user','content':json.dumps(ctx)}]}
    with urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:11434/api/chat',data=json.dumps(brief_request).encode(),headers={'Content-Type':'application/json'}),timeout=600) as r:brief_response=json.load(r)
    (HERE/(ctx['title'].replace(' ','_')+'_planning_brief.json')).write_text(json.dumps({'request':brief_request,'response':brief_response},indent=2))
    if not brief_response.get('message',{}).get('content'):raise ValueError('Local model did not complete its structured brief; regenerate. No new proposal was produced.')
    brief=json.loads(brief_response['message']['content'])
    from adaptive import validate_policy
    validate_policy(brief['spatial_policy'])
    constrained_schema=schema(ctx)
    for key,value in brief['spatial_policy'].items():constrained_schema['properties']['spatial_policy']['properties'][key]['enum']=[value]
    instructions+=' The preliminary spatial brief is model-inferred, not a cached result. Preserve its policy exactly while choosing supported actual-instance relationships: '+json.dumps(brief)
    payload={'model':model,'stream':False,'think':False,'format':constrained_schema,'options':{'temperature':0,'seed':42,'num_ctx':8192,'num_predict':1800},'messages':[{'role':'system','content':instructions},{'role':'user','content':json.dumps(ctx)}]}
    cache=json.loads((HERE/'results.json').read_text()) if (HERE/'results.json').exists() else {}
    previous=None if fresh else next((r for r in cache.get('results',[]) if r['context']==ctx and r['interpreter'].get('model')==model),None)
    def call():
        with urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:11434/api/chat',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'}),timeout=600) as r:return json.load(r)
    response=previous['interpreter']['raw_response'] if previous else call();(HERE/(ctx['title'].replace(' ','_')+'_raw_membership.json')).write_text(json.dumps(response,indent=2));attempts=[response];value=decode(response['message']['content'],ctx);issues=semantic_errors(value,ctx)
    initial=list(issues)
    (HERE/(ctx['title'].replace(' ','_')+'_initial_model.json')).write_text(json.dumps(response,indent=2))
    if issues:
        payload['messages'] += [{'role':'assistant','content':response['message']['content']},{'role':'user','content':'Correct these semantic errors once: '+json.dumps(issues)+'. Return only corrected JSON; preserve the design intention.'}]
        response=call();attempts.append(response);value=decode(response['message']['content'],ctx);issues=semantic_errors(value,ctx)
    (HERE/(ctx['title'].replace(' ','_')+'_final_model.json')).write_text(json.dumps(response,indent=2))
    return value,{'planning_brief':{'request':brief_request,'raw_response':brief_response,'interpreted':brief},'duration_seconds':round(time.monotonic()-started,3),'origin':'Ollama structured output','model':response.get('model',model),'raw_response':response,'request':payload,'attempts':attempts,'initial_semantic_errors':initial,'remaining_semantic_errors':issues}

def authored_constraints(ctx):
    # 无模型时仅作为明确标注的规划器单元输入，不能冒充语言理解结果。
    types={k:[i['instance_id'] for i in ctx['instances'] if i['category']==k] for k in ['chair','sofa','side_table','cabinet','staircase','column','arch']};all_ids=[i['instance_id'] for i in ctx['instances']]
    def c(kind,subjects,target=None):return dict(relation=kind,subjects=subjects,target=target)
    if types['column']:cs=[c('symmetry',types['column'],types['arch'][0]),c('repetition',types['column'],types['arch'][0]),c('alignment',types['column'],types['arch'][0]),c('focal_point',types['arch']),c('clear_circulation',all_ids,types['arch'][0])]
    elif len(all_ids)==1:cs=[c('alignment',types['staircase']),c('focal_point',types['staircase']),c('clear_circulation',all_ids)]
    else:cs=[c('clustering',types['chair']+types['sofa']+types['side_table']),c('facing',types['chair']+types['sofa']),c('wall_adjacency',types['staircase']+types['cabinet']),c('clear_circulation',all_ids)]
    return validate(dict(summary=ctx['intent'],constraints=cs),ctx)

def proposal(canvas,meaning):
    # 仅在隔离候选中调整围护，电影物件尺寸及受保护变换不变。
    if "spatial_policy" in meaning:
        from adaptive import build
        result=build(canvas,meaning,context(canvas)["player"])
        if result is not None:return result
    return legacy_proposal(canvas,meaning)

def legacy_proposal(canvas,meaning):
    state=deepcopy(canvas['state']);nodes=state['translation']['nodes'];live={i['instance_id']:i for i in context(canvas)['instances']};active={k:nodes[k] for k in live};before=deepcopy(active);constraints=meaning['constraints'];warnings=[];applied=[]
    room=state['translation']['architectural_assembly']['rooms'][0];cx,cz=room['cx'],room['cz'];x0,x1=cx-room['w']/2,cx+room['w']/2;z0,z1=cz-room['d']/2,cz+room['d']/2
    def eligible(ids,types):return [active[k] for k in ids if k in active and active[k]['type'] in types]
    def place(n,x,z,yaw=0):
        if architecture.protected(n):warnings.append(n['instance_id']+': protected transform retained');return
        n['position'].update(x=round(x,5),z=round(z,5));n['rotation']['y']=yaw
    def requested(relation):return [c for c in constraints if c['relation']==relation]
    # 关系有固定优先顺序，与模型返回顺序无关；不从模型读取坐标。
    arch=next((n for n in active.values() if n['type']=='arch'),None)
    if arch and (requested('focal_point') or any(c['target']==arch['instance_id'] and c['relation'] in ('symmetry','repetition','alignment') for c in constraints)):place(arch,cx,z0+arch['dimensions']['depth']/2+.5);applied.append('Arch is the axial focal point')
    col_ids={k for c in constraints if c['relation'] in ('symmetry','repetition','alignment') for k in c['subjects']}
    cols=eligible(sorted(col_ids),('column',))
    if cols and (requested('symmetry') or requested('repetition') or requested('alignment')):
        # 以原蒙太奇左右分组并保留各组次序，创建两排相同节奏的柱列。
        by_x=sorted(cols,key=lambda n:(live[n['instance_id']]['montage']['position']['x'],n['instance_id']));half=len(by_x)//2;left=by_x[:half];right=by_x[half:];width=max(n['dimensions']['width'] for n in cols);aisle=max(1.6,(arch['dimensions']['width']*.54 if arch else 2));spacing=max(1.3,max(n['dimensions']['depth'] for n in cols)+.65);back=(arch['position']['z']+1 if arch else -3)
        spacing=min(spacing,(z1-.4-max(n['dimensions']['depth'] for n in cols)/2-back)/max(1,max(len(left),len(right))-1))
        if spacing<max(n['dimensions']['depth'] for n in cols)+.3:raise ValueError('Insufficient room for the requested column repetition and clearance')
        for side,row in [(-1,left),(1,right)]:
            row.sort(key=lambda n:live[n['instance_id']]['montage']['position']['y'])
            for i,n in enumerate(row):place(n,cx+side*(aisle/2+width/2),back+i*spacing)
        applied.append('Two symmetric repeated column rows; central clear width '+str(round(aisle,2)))
    cluster_ids={k for c in requested('clustering') for k in c['subjects']};seats=eligible(sorted(cluster_ids),('chair','sofa'));tables=eligible(sorted(cluster_ids),('side_table',));social=(min(cx-2,0),z1-3)
    if seats:
        # 社交区域没有虚构咖啡桌：座椅朝向共享空地，边几在侧面。
        for n in seats:
            if n['type']=='sofa':place(n,social[0],social[1]-1.4,0)
            else:place(n,social[0]-1.6,social[1]+.1,90)
        for n in tables:place(n,social[0]-1.8,social[1]-1.2)
        applied.append('Seating clusters around an empty social center; table remains a side table')
    wall_ids={k for c in requested('wall_adjacency') for k in c['subjects']};stairs=eligible(sorted(wall_ids),('staircase',))
    for n in stairs:place(n,x1-n['dimensions']['width']/2-.5,z0+.8+5*n['dimensions']['depth']/6+2.4);applied.append('Stair runs parallel to one side, outside seating cluster')
    for n in eligible(sorted(wall_ids),('cabinet',)):place(n,x0+n['dimensions']['depth']/2+.3,social[1]-2.6,90);applied.append('Cabinet near the left boundary')
    if seats and requested('clear_circulation'):
        for n in active.values():
            if n['type']=='christmas_tree':place(n,x0+n['dimensions']['width']/2+.4,z1-n['dimensions']['depth']/2-.4)
        applied.append('Entry axis reserved; tree moved away from the seating approach')
    if len(active)==1 and requested('alignment'):
        n=next(iter(active.values()));place(n,cx,n['position']['z']);applied.append('Central ceremonial axis; existing stair is already close to axial')
    # 面向关系只调朝向，不改变锁定坐标或创造新物件。
    for c in requested('facing'):
        target=active.get(c['target']);tx,tz=(target['position']['x'],target['position']['z']) if target else social
        for n in eligible(c['subjects'],('chair','sofa','cabinet','side_table')):
            if not architecture.protected(n):n['rotation']['y']=round(math.degrees(math.atan2(tx-n['position']['x'],tz-n['position']['z'])),3)
    # 已有落台关系由原有对齐函数更新，旧的无效端点不参与新规划。
    for k,r in state['translation'].get('assembly',{}).get('relationships',{}).items():
        if r.get('enabled') and r['kind']=='stair_to_landing' and r['from'] in active:
            target=state['translation']['assembly']['supports'].get(r['to'])
            if target and not target.get('removed'):
                if len(active)==1 and not architecture.protected(active[r['from']]):target['dimensions']['depth']=max(target['dimensions']['depth'],3.2)
                if len(active)==1 and not architecture.protected(active[r['from']]):
                    n=active[r['from']];depth=target['dimensions']['depth'];n.setdefault('supports',{})
                    # 落台加深时沿用原支持覆盖参数，栏杆和立柱随之延长，避免留下无护边。
                    for side in (-1,1):
                        n['supports'].setdefault('passage_wall_'+str(side),{}).update(z=-5*n['dimensions']['depth']/6-depth/2,d=depth)
                        for i in range(n.get('density',3)):n['supports'].setdefault(f'column_{side}_{i}',{}).update(z=-5*n['dimensions']['depth']/6-.15-(i+.5)*(depth-.3)/max(1,n.get('density',3)))
                assembly.align(state,k)
    # 原围护保持不变；复用既有同步与验证，不让自动规划器覆盖候选意图。
    a=architecture.sync(state)
    # 落台和梯段的路线随临时实例更新，仍交由原有碰撞器验证。
    for route in a.get('stairs',[]):
        n=active[route['instance_id']];d=n['dimensions']['depth'];h=n['dimensions']['height']
        route['entry']=architecture.world(n,0,0,d/6+.45);route['exit']=architecture.world(n,0,h,-5*d/6-.12)
        landing=next((v for v in state['translation']['assembly']['supports'].values() if not v.get('removed') and v.get('replaces',{}).get('owner')==route['instance_id']),None)
        route['landing']={**landing['position'],'y':h+n['position']['y']} if landing else architecture.world(n,0,h,-5*d/6-1.2)
    # 新通路只用于实验验证，不写入用户连接图。
    if seats:a['route_requirements'].append({'id':'intent:seating-access','kind':'intent-check','origin':'prototype-constraint-check','points':[{'x':social[0],'y':0,'z':social[1]}]})
    if cols and arch:a['route_requirements'].append({'id':'intent:central-passage','kind':'intent-check','origin':'prototype-constraint-check','points':[{'x':arch['position']['x'],'y':0,'z':arch['position']['z']+.8},{'x':arch['position']['x'],'y':0,'z':arch['position']['z']-.3}]})
    if requested('focal_point') and arch is None:applied.append('Focal stair designation retained; it does not override seating or lock constraints')
    errors=architecture.validate(a)
    a['constraints']={'generation_conflicts':[], 'edit_validation':errors}
    for k,n in active.items():
        if architecture.protected(before[k]):assert all(n[v]==before[k][v] for v in ('position','rotation','dimensions'))
        assert n['dimensions']==before[k]['dimensions']
    # 未满足的边界/碰撞约束必须可见，不以返回 JSON 冒充建筑规划成功。
    return dict(assembly=a,changes=[{'instance_id':k,'before':before[k]['position'],'after':n['position'],'rotation_before':before[k]['rotation'],'rotation_after':n['rotation']} for k,n in active.items() if before[k]['position']!=n['position'] or before[k]['rotation']!=n['rotation']],support_changes=[{'support_id':b['id'],'before':old,'after':b} for b in a['boxes'] for old in canvas['state']['translation']['architectural_assembly']['boxes'] if b['id']==old['id'] and any(b[k]!=old[k] for k in ('x','y','z','w','h','d'))],checks=a['constraints'],warnings=warnings,applied=applied,origin='Deterministic authored placement; model only chooses relations')

def run(model=None):
    document=json.loads(PROJECT.read_text());snapshot=hashlib.sha256(PROJECT.read_bytes()).hexdigest();HERE.joinpath('input_snapshot.json').write_text(json.dumps(document,indent=2));results=[]
    for c in document['state']['canvases']:
        ctx=context(c);(HERE/(c['title'].replace(' ','_')+'_context.json')).write_text(json.dumps(ctx,indent=2));provenance={'origin':'Hand-authored planner test; NOT model inference'}
        if model:meaning,provenance=interpret(ctx,model)
        else:meaning=authored_constraints(ctx)
        if provenance.get('remaining_semantic_errors'):raise ValueError('Unresolved model semantics: '+str(provenance['remaining_semantic_errors']))
        candidate=proposal(c,meaning)
        # 通过既有只读端点取材，保留 URL 引用，不复制图片或模型。
        source=get('/connected/api/input?project='+document['project_id']+'&canvas='+c['canvas_id'])
        if source['architectural_assembly']['geometry_hash']!=c['state']['translation']['architectural_assembly']['geometry_hash']:raise RuntimeError('Production changed during snapshot; rerun from latest revision')
        results.append(dict(title=c['title'],context=ctx,meaning=meaning,interpreter=provenance,input=source,before=c['state']['translation']['architectural_assembly'],proposal=candidate))
        print(c['title'],provenance['origin'],candidate['checks'],flush=True)
    if hashlib.sha256(PROJECT.read_bytes()).hexdigest()!=snapshot:raise RuntimeError('Production changed during the experiment; do not present a stale comparison')
    (HERE/'results.json').write_text(json.dumps(dict(source_revision=document['revision'],source_hash=snapshot,model_status=model or 'No installed model; inference not tested',results=results),indent=2))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--model');args=parser.parse_args();run(args.model)
