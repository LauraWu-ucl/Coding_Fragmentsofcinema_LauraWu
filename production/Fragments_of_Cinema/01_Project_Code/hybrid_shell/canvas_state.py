"""版本化画布兼容层：电影只记录出处，资产共享，空间编辑按独立画布保存。"""
from copy import deepcopy
import re
import uuid

SCHEMA='fragments-of-cinema.canvases/1'
LOCAL=('montage','spatial','translation','derivatives','provenance')

def enabled(state):return state.get('canvas_schema')==SCHEMA

def local(state):return {k:deepcopy(state[k]) for k in LOCAL if k in state}

def merge_records(target,records,kind):
    # 同一稳定 ID 不得对应另一份像素/掩膜；合并失败由外层修订事务整体回滚。
    for identity,record in records.items():
        if identity in target and target[identity]!=record:
            old=target[identity]
            if kind!='source' or {k:v for k,v in old.items() if k!='masks'}!={k:v for k,v in record.items() if k!='masks'}:
                raise ValueError('Conflicting '+kind+' identity: '+identity)
            for mask in record.get('masks',[]):
                if mask not in old.setdefault('masks',[]):old['masks'].append(deepcopy(mask))
        else:target[identity]=deepcopy(record)

def evidence(fragment):
    return dict(source_id=fragment['source_scene_id'],assets=deepcopy(fragment['assets']),source_derived=deepcopy(fragment['source_derived']))

def validate_montage(state,montage):
    """允许跨电影，但只允许本项目登记的来源和已确认的真实蒙版。"""
    if not montage:return
    assets=state['project_assets']
    for f in montage['fragments']:
        source=f['source_scene_id']
        if source not in assets['sources']:raise ValueError('Scene is not registered in this project: '+source)
        if not f['assets'].get('mask'):continue
        fid=f.get('authored',{}).get('attributes',{}).get('library_fragment_id',f['fragment_id'])
        confirmed=assets['fragments'].get(fid)
        if confirmed:
            expected={'mask':confirmed['mask']['mask_sha256'],'cutout':confirmed['mask']['cutout_sha256'],'source':confirmed['source_sha256']}
            if confirmed['source_id']!=source or any(f['assets'][role]['sha256']!=digest for role,digest in expected.items()):raise ValueError('Confirmed fragment evidence mismatch')
        elif assets['mask_evidence'].get(fid)!=evidence(f):raise ValueError('Mask is not owned by this project: '+fid)

def project(state):
    """向既有模块投影全项目资产与活动画布；旧世界字段只是兼容视图。"""
    assets=state['project_assets'];state['selection']=deepcopy(assets['selection']);state['scenes']=deepcopy(assets['sources']);state['extraction']={'fragments':deepcopy(assets['fragments'])}
    active=state['active_canvas_id'];canvas=next((c for c in state['canvases'] if c['canvas_id']==active),None)
    if canvas is None:raise ValueError('Unknown active spatial canvas')
    for key in LOCAL:state.pop(key,None)
    state.update(deepcopy(canvas['state']));state['active_world_id']=active
    # 只在活动兼容视图上投影选择，防止旧界面重复累加项目素材数量。
    state['film_worlds']=[dict(world_id=c['canvas_id'],film_key=None,film_id=None,film_title=c['title'],state={**deepcopy(c['state']), 'selection':deepcopy(assets['selection']) if c['canvas_id']==active else [],'scenes':deepcopy(assets['sources']) if c['canvas_id']==active else {},'extraction':{'fragments':deepcopy(assets['fragments']) if c['canvas_id']==active else {}}},ports=deepcopy(c.get('ports',{'entry':None,'exit':None}))) for c in state['canvases']]
    state['world_transitions']=[]

def commit(state):
    assets=state['project_assets']
    # 顶层是既有引擎的工作视图；确认切片和来源增加后原子回存共享目录。
    assets['selection']=deepcopy(state['selection']);assets['sources']=deepcopy(state['scenes']);assets['fragments']=deepcopy(state.get('extraction',{}).get('fragments',{}))
    validate_montage(state,state.get('montage'))
    canvas=next((c for c in state['canvases'] if c['canvas_id']==state['active_canvas_id']),None)
    if canvas is None:raise ValueError('Unknown active spatial canvas')
    canvas['state']=local(state);project(state)

def migrate(state):
    """显式迁移只复制结构、不合并布局；原始修订仍可撤销恢复。"""
    if enabled(state):return
    if state.get('canvas_schema'):raise ValueError('Unsupported canvas schema')
    old=deepcopy(state);worlds=old.get('film_worlds',[])
    if worlds:
        # 活动顶层视图优先，防止把尚未提交的当前画布变成旧快照。
        worlds=deepcopy(worlds)
        active=next((w for w in worlds if w['world_id']==old.get('active_world_id')),None)
        if active is None:raise ValueError('Unknown legacy active world')
        active['state']={k:deepcopy(old[k]) for k in ('selection','scenes','extraction',*LOCAL) if k in old}
    else:worlds=[dict(world_id='canvas:'+str(uuid.uuid4()),film_title=old['title'],state=old)]
    assets=dict(selection=[],sources={},fragments={},mask_evidence={});canvases=[]
    for w in worlds:
        s=w['state']
        assets['selection']+= [i for i in s.get('selection',[]) if i not in assets['selection']]
        merge_records(assets['sources'],s.get('scenes',{}),'source');merge_records(assets['fragments'],s.get('extraction',{}).get('fragments',{}),'fragment')
        for f in (s.get('montage') or {}).get('fragments',[]):
            if f['assets'].get('mask'):
                fid=f.get('authored',{}).get('attributes',{}).get('library_fragment_id',f['fragment_id'])
                merge_records(assets['mask_evidence'],{fid:evidence(f)},'mask evidence')
        canvases.append(dict(canvas_id=w['world_id'],title=w.get('film_title') or old['title'],state=local(s),ports=deepcopy(w.get('ports',{'entry':None,'exit':None}))))
    state['canvas_schema']=SCHEMA;state['project_assets']=assets;state['canvases']=canvases;state['active_canvas_id']=old.get('active_world_id') if old.get('active_world_id') else canvases[0]['canvas_id']
    state['canvas_migration']={'from_schema':old.get('film_worlds_schema','single-space/legacy'),'method':'preserve-independent-layouts','reversible_by':'project revision undo; original revisions unchanged'}
    validate_envelope(state);project(state)
    for c in canvases:validate_montage(state,c['state'].get('montage'))

def select(state,ids,store):
    for source in ids:store.add_scene(state,source)
    state['selection']=list(ids);commit(state)

def switch(state,canvas_id):
    if canvas_id not in [c['canvas_id'] for c in state['canvases']]:raise ValueError('Unknown spatial canvas')
    commit(state);state['active_canvas_id']=canvas_id;project(state)

def add(state,store,title):
    if not isinstance(title,str) or not 1<=len(title.strip())<=200:raise ValueError('Canvas title must contain 1–200 characters')
    commit(state);canvas=dict(canvas_id='canvas:'+str(uuid.uuid4()),title=title.strip(),state=local(store.empty_state(state['title'])))
    state['canvases'].append(canvas);state['active_canvas_id']=canvas['canvas_id'];project(state)

def remove(state,identity,confirmation):
    if confirmation!=identity:raise ValueError('Confirm the exact spatial canvas before removal')
    if len(state['canvases'])<=1:raise ValueError('Keep at least one spatial canvas')
    if identity not in [c['canvas_id'] for c in state['canvases']]:raise ValueError('Unknown spatial canvas')
    commit(state);state['canvases']=[c for c in state['canvases'] if c['canvas_id']!=identity]
    if state['active_canvas_id']==identity:state['active_canvas_id']=state['canvases'][0]['canvas_id']
    project(state)

def validate_envelope(state):
    if not enabled(state):raise ValueError('Unsupported canvas schema')
    canvases=state.get('canvases');assets=state.get('project_assets')
    if not isinstance(canvases,list) or not 1<=len(canvases)<=400 or not isinstance(assets,dict):raise ValueError('Invalid canvas project')
    ids=[]
    for c in canvases:
        if not isinstance(c,dict):raise ValueError('Invalid spatial canvas')
        cid=c.get('canvas_id')
        if not isinstance(cid,str) or not re.fullmatch(r'(?:world:[a-f0-9]{20}|canvas:[a-f0-9-]{36})',cid):raise ValueError('Invalid canvas identity')
        if cid in ids or not isinstance(c.get('state'),dict) or set(c['state'])-set(LOCAL):raise ValueError('Invalid or duplicate canvas state')
        if not isinstance(c.get('title'),str) or not 1<=len(c['title'])<=200:raise ValueError('Invalid canvas title')
        ids.append(cid)
    if state.get('active_canvas_id') not in ids:raise ValueError('Unknown active spatial canvas')
    selected=assets.get('selection')
    if not isinstance(selected,list) or len(selected)>400 or any(not isinstance(i,str) for i in selected) or len(selected)!=len(set(selected)):raise ValueError('Invalid project selection')
    for key in ('sources','fragments','mask_evidence'):
        if not isinstance(assets.get(key),dict):raise ValueError('Invalid shared asset catalog')
    if not set(assets['selection'])<=set(assets['sources']):raise ValueError('Selection has unregistered sources')

    # 目录只能使用稳定身份；来源及掩膜文件随后仍走既有验证器。
    for identity,record in assets['sources'].items():
        if not isinstance(identity,str) or not isinstance(record,dict) or record.get('record_id')!=identity:raise ValueError('Invalid source catalog identity')
    for identity,fragment in assets['fragments'].items():
        if not isinstance(identity,str) or not isinstance(fragment,dict) or fragment.get('fragment_id')!=identity or fragment.get('source_id') not in assets['sources']:raise ValueError('Invalid confirmed fragment catalog identity')


def identity(state,project_id):
    """名称和排列顺序绝不参与身份判断；旧单空间项目保留稳定兼容身份。"""
    return state.get('active_canvas_id') or state.get('active_world_id') or 'single:'+project_id


def view(document,canvas_id=None):
    """只读绑定视图：读取指定画布不切换磁盘活动空间，也不提交任何几何。"""
    result=deepcopy(document)
    if canvas_id:
        state=result['state']
        if enabled(state):
            if canvas_id not in {c['canvas_id'] for c in state['canvases']}:raise ValueError('Canvas does not belong to this project')
            state['active_canvas_id']=canvas_id;project(state)
        elif canvas_id in {w['world_id'] for w in state.get('film_worlds',[])}:
            import film_worlds
            film_worlds.switch(state,canvas_id)
        elif identity(state,result['project_id'])!=canvas_id:raise ValueError('Unknown legacy editing space')
    result['view_canvas_id']=identity(result['state'],result['project_id'])
    return result


class ReadView:
    """为原 WorldService 提供相同的只读存储接口，兼容旧单空间项目。"""
    def __init__(self,store,canvas_id):self.store,self.canvas_id=store,canvas_id
    def read(self,project_id):return view(self.store.read(project_id),self.canvas_id)
