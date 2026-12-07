"""可选意图事务：推理只生成临时提案，批准后才走原有项目修订与撤销。"""
from copy import deepcopy
from threading import Lock,RLock
import json,math,time,secrets,datetime,re
import architectural_engine as architecture
import canvas_state,workflow
from state import RevisionConflict
import spatial_intent_core as core

def canvas_identity(state,project_id):
    return state.get('active_canvas_id') or state.get('active_world_id') or 'single:'+project_id

def snapshot(state):
    # 只比对当前空间；全局修订还会保护其他画布与共享资产的并发修改。
    return architecture.fingerprint(canvas_state.local(state))

def canonical_enclosure(candidate):
    """沿用 B3 既有边界命名和开口格式，几何及材质不另行生成。"""
    a=candidate['assembly']
    for b in a['boxes']:
        match=re.fullmatch(r'intent:(living|stair|open):auth:boundary:(west|east|north|south):(.*)',b['id'])
        if match:
            zone,side,part=match.groups();b['id']=b['geometry_id']='auth:boundary:'+side+':intent-'+zone+'-'+part
    if isinstance(a.get('openings'),list):
        exterior={side:[] for side in ('north','south','east','west')};interior=[]
        for opening in a['openings']:
            o=deepcopy(opening);side=o['side']
            if side not in exterior:interior.append(o);continue
            o.update(u=o['z'] if side in ('east','west') else o['x'],bottom=0,origin='procedural-functional-entry',authorship='approved spatial intent; not recovered film architecture')
            exterior[side].append(o)
        a['openings']=exterior;a['intent_interior_openings']=interior
    a['geometry_hash']=architecture.fingerprint({'instances':a['instances'],'boxes':a['boxes'],'materials':a['materials']})
    return candidate

def verify_candidate(state,candidate):
    """模型没有几何写权限：只接受原布局器输出且保持真实身份、尺寸和锁。"""
    a=candidate['assembly'];architecture.validate_persisted(a,state)
    before=state['translation']['architectural_assembly'];original={i['instance_id']:i for i in before['instances']};items={i['instance_id']:i for i in a['instances']}
    if set(original)!=set(items):raise ValueError('Proposal omitted or added source instances; nothing was saved')
    for identity,old in original.items():
        new=items[identity];n=state['translation']['nodes'][identity]
        for key in ('geometry_id','source_id','fragment_id','provenance','origin'):
            if new.get(key)!=old.get(key):raise ValueError('Proposal changed source provenance')
        if new['node']['dimensions']!=n['dimensions'] or new['node'].get('type')!=n.get('type'):raise ValueError('Proposal changed original geometry or dimensions')
        for key in ('transform_locked','manual_transform'):
            if new['node'].get(key)!=n.get(key):raise ValueError('Proposal changed transform protection')
        if architecture.protected(n) and any(new['node'][key]!=n[key] for key in ('position','rotation','dimensions')):raise ValueError('Protected instance changed; unlock it explicitly or revise the intention')
    supports=state['translation'].get('assembly',{}).get('supports',{});next_supports=candidate['assembly_state'].get('supports',{})
    for identity,old in supports.items():
        if architecture.protected(old) or old.get('generated_by')=='manual':
            if next_supports.get(identity)!=old:raise ValueError('Proposal conflicts with protected/authored support '+identity)
            original_box=next((b for b in before['boxes'] if b['id']==identity),None);new_box=next((b for b in a['boxes'] if b['id']==identity),None)
            if original_box and new_box!=original_box:raise ValueError('Proposal would replace an authored boundary; keep its enclosure or revise the intention')
    # 共享来源、二维关系与画布外的内容没有赋给候选任何写入口。
    errors=architecture.validate(a);a['constraints']['edit_validation']=errors
    return errors

def legacy_status(candidate,meaning):
    if 'constraint_results' in candidate:return
    # 旧柱列/单梯适配器仍然可用；未实现的围护策略必须明确说明。
    a=candidate['assembly'];nodes={i['instance_id']:i['node'] for i in a['instances']};report=[]
    for c in meaning['constraints']:
        group=[nodes[k] for k in c['subjects']];kind=c['relation'];status='fulfilled';reason='Executed existing '+kind+' placement adapter.'
        if any(architecture.protected(n) for n in group):status='partial';reason='Protected transforms retained; only eligible instances changed.'
        if kind=='clear_circulation':status='pending_navigation';reason='Requires the existing exact collision-route check.'
        if kind=='symmetry':
            xs=sorted(n['position']['x'] for n in group);cx=a['rooms'][0]['cx'];good=all(abs(x+y-2*cx)<.04 for x,y in zip(xs,reversed(xs)))
            if not good:status='unfulfilled';reason='Existing instances cannot meet the requested mirrored axis without changing protected geometry.'
        if kind=='alignment' and any(n['type']=='staircase' for n in group) and any(abs(n['position']['x']-a['rooms'][0]['cx'])>.03 for n in group):status='unfulfilled';reason='Stair axis did not reach the enclosure centre.'
        report.append(dict(constraint=kind,subjects=c['subjects'],status=status,reason=reason))
    report.append(dict(constraint='enclosure policy',status='partial',reason='This inventory uses the accepted column/single-stair adapter; its existing enclosure is retained. Adaptive living/stair enclosure sizing requires seating plus one staircase.'))
    if not any(r['constraint']=='clear_circulation' for r in report):report.append(dict(constraint='clear_circulation',status='pending_navigation',reason='Mandatory existing collision-route validation.'))
    candidate['constraint_results']=report

class SpatialIntentService:
    def __init__(self,store,worlds,model='qwen3:4b'):
        self.store,self.worlds,self.model=store,worlds,model;self.records={};self.lock=RLock();self.inference_lock=Lock()
    def generate(self,p):
        if set(p) not in ({'project_id','canvas_id','intent'},{'project_id','canvas_id','intent','revision'}) or not isinstance(p['intent'],str) or not 5<=len(p['intent'].strip())<=3000:raise ValueError('Enter a Spatial Intent of 5–3000 characters')
        document=self.store.read(p['project_id']);state=document['state'];cid=canvas_identity(state,document['project_id'])
        if p.get('revision',document['revision'])!=document['revision']:raise RevisionConflict('Project revision changed. Reload this canvas before inference.')
        if p['canvas_id']!=cid:raise RevisionConflict('Active canvas changed. Reload Translate before generating a proposal.')
        report=workflow.assessment(state)
        if not report['has_assembly'] or report['needs_update']:raise ValueError('Generate and save the current Compose layout first. Spatial Intent only proposes edits to current saved geometry.')
        if not self.inference_lock.acquire(False):raise ValueError('Another local inference is running. Wait, or keep using manual generation.')
        try:
            canvas=dict(canvas_id=cid,title=next((c['title'] for c in state.get('canvases',[]) if c['canvas_id']==cid),state['title']),state=canvas_state.local(state))
            ctx=core.context(canvas,p['intent'].strip());meaning,inference=core.interpret(ctx,self.model,fresh=True)
            if inference['remaining_semantic_errors']:raise ValueError('Unsupported model constraints: '+str(inference['remaining_semantic_errors']))
            candidate=canonical_enclosure(core.proposal(canvas,meaning));validation=verify_candidate(state,candidate);legacy_status(candidate,meaning)
            latest=self.store.read(document['project_id'])
            if latest['revision']!=document['revision'] or canvas_identity(latest['state'],document['project_id'])!=cid:raise RevisionConflict('Project changed during inference. No geometry was saved; generate again.')
            source=self.worlds.input(document['project_id'],document['revision'])
            token=secrets.token_urlsafe(32);record=dict(proposal_id=token,request_id=secrets.token_hex(12),created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),created=time.time(),project_id=document['project_id'],canvas_id=cid,revision=document['revision'],source_signature=snapshot(state),context=ctx,meaning=meaning,interpreter=inference,before=deepcopy(state['translation']['architectural_assembly']),proposal=candidate,input=source,can_apply=not validation['errors'])
            with self.lock:
                self.records={k:v for k,v in self.records.items() if time.time()-v['created']<1800}
                if len(self.records)>=32:self.records.pop(next(iter(self.records)))
                self.records[token]=record
            return deepcopy(record)
        except RevisionConflict:raise
        except Exception as error:
            # 推理不可用时不影响原来的手工生成、已有装配或已确认资产。
            raise ValueError('Spatial Intent could not generate a proposal: '+str(error)+'. Check local Ollama/qwen3:4b or revise the intention. Manual generation remains available.') from error
        finally:self.inference_lock.release()
    def record(self,token,project_id):
        if not isinstance(token,str):raise ValueError('Missing proposal identity')
        with self.lock:r=self.records.get(token)
        if not r or time.time()-r['created']>1800:raise ValueError('Proposal expired or service restarted. Generate again; saved geometry is unchanged.')
        if r['project_id']!=project_id:raise ValueError('Proposal belongs to a different project')
        return deepcopy(r)
    def discard(self,p):
        r=self.record(p.get('proposal_id'),p.get('project_id'))
        if p.get('canvas_id',r['canvas_id'])!=r['canvas_id']:raise ValueError('Proposal belongs to a different canvas')
        with self.lock:self.records.pop(r['proposal_id'],None)
        return dict(discarded=True,request_id=r['request_id'])
    def apply_to_state(self,state,project_id,revision,p):
        if set(p)!={'proposal_id','canvas_id','navigation'}:raise ValueError('Invalid proposal approval')
        r=self.record(p['proposal_id'],project_id)
        if r['revision']!=revision or r['canvas_id']!=canvas_identity(state,project_id) or p['canvas_id']!=r['canvas_id'] or snapshot(state)!=r['source_signature']:raise RevisionConflict('Proposal is stale: this canvas or project changed. Generate a new proposal; no edits were overwritten.')
        candidate=r['proposal'];errors=verify_candidate(state,candidate)
        if errors['errors']:raise ValueError('Resolve proposal placement errors before applying: '+'; '.join(errors['errors']))
        a=candidate['assembly'];nav=p['navigation'];expected={q['id'] for q in a.get('route_requirements',[])+a.get('stairs',[])}
        if not isinstance(nav,dict) or nav.get('valid') is not True or nav.get('geometry_hash')!=a['geometry_hash'] or not isinstance(nav.get('results'),list) or len(nav['results'])>800 or any(q.get('valid') is not True for q in nav['results']) or not expected<={q.get('id') for q in nav['results']}:raise ValueError('The exact proposal must pass all walking and stair collision routes before Apply')
        # 在现有 ProjectStore.update 锁内仅替换活动画布的三维切片；原撤销栈自然记录本次批准。
        t=state['translation']
        for item in a['instances']:t['nodes'][item['instance_id']]=deepcopy(item['node'])
        t['assembly']=deepcopy(candidate['assembly_state']);t['architectural_assembly']=deepcopy(a)
        statuses=deepcopy(candidate['constraint_results'])
        for q in statuses:
            if q['status']=='pending_navigation':q.update(status='fulfilled',reason='Existing exact collision controller validated all entry, social and stair/landing routes.')
        t['spatial_intent']=dict(request_id=r['request_id'],intent=r['context']['intent'],canvas_id=r['canvas_id'],base_revision=r['revision'],applied_revision=revision+1,created_at=r['created_at'],context=r['context'],meaning=r['meaning'],inference=r['interpreter'],constraint_results=statuses,navigation={k:nav[k] for k in ('valid','geometry_hash')}|{'results':[dict(id=q['id'],valid=q['valid']) for q in nav['results']]},origin='Human-approved model constraints; deterministic authored geometry, not metric reconstruction')
        architecture.sync(state)
