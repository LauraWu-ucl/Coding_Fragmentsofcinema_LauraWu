"""同一项目内的电影世界分区；活动视图复用既有提取、编辑和建筑引擎。"""
from copy import deepcopy
# 新画布模型优先；电影分区逻辑只用于未迁移的旧项目。
import canvas_state
from hashlib import sha256
from urllib.parse import urlparse

SCHEMA='fragments-of-cinema.film-worlds/1'
ARCHIVE_FILMS={}

def register_films(records):
    # 旧片段缺电影 ID 时，仅允许唯一且同名的已记录电影交叉索引；不改原元数据。
    for r in records:
        if r.get('film_id') and r.get('film_title'):ARCHIVE_FILMS.setdefault(r['film_title'].strip().casefold(),set()).add(r['film_id'])

KEYS=('selection','scenes','extraction','montage','spatial','translation','derivatives','provenance')

def snapshot(state):
    return {k:deepcopy(state[k]) for k in KEYS if k in state}

def identity(metadata):
    # 优先使用来源已有电影 ID；旧 FilmGrab 记录只使用已记录电影页面，不推测外部 ID。
    fid=metadata.get('film_id')
    if isinstance(fid,str) and fid.strip():return ('film:'+fid,fid,'recorded film_id')
    page=metadata.get('source_page') or metadata.get('source')
    if isinstance(page,str) and urlparse(page).hostname=='film-grab.com':
        matches=ARCHIVE_FILMS.get(str(metadata.get('film_title','')).strip().casefold(),set())
        if len(matches)==1:
            fid=next(iter(matches));return ('film:'+fid,fid,'recorded film page + unique archive film-title crosswalk')
        return ('film-page:'+page.rstrip('/'),None,'recorded film source page')
    raise ValueError('Film identity is unverified. A recorded film ID or verified film page is required before creating a film world.')

def source_metadata(state,source):
    scene=state.get('scenes',{}).get(source)
    if scene:return scene['metadata']
    for f in (state.get('montage') or {}).get('fragments',[]):
        if f['source_scene_id']==source:return f['source_derived']['film_provenance']
    raise ValueError('Unknown world source: '+source)

def sources(state):
    return set(state.get('selection',[]))|{f['source_scene_id'] for f in (state.get('montage') or {}).get('fragments',[])}|{f['source_id'] for f in state.get('extraction',{}).get('fragments',{}).values()}

def commit(state):
    if canvas_state.enabled(state):return canvas_state.commit(state)
    if 'film_worlds' not in state:return
    worlds=state['film_worlds'];active=state.get('active_world_id')
    if not worlds:return
    world=next((w for w in worlds if w['world_id']==active),None)
    if world is None:raise ValueError('Unknown active film world')
    # 后端写入前验证所有活动来源，禁止跨世界借用片段或图层。
    for source in sources(state):
        if identity(source_metadata(state,source))[0]!=world['film_key']:raise ValueError('Source belongs to another film world')
    world['state']=snapshot(state)
    state['world_transitions']=[dict(from_world=a['world_id'],to_world=b['world_id'],destination_material_world=b['world_id'],entry=None,exit=None,status='reserved_not_implemented') for a,b in zip(worlds,worlds[1:])]

def load(state,world):
    if canvas_state.enabled(state):
        state['active_canvas_id']=world['world_id'];return canvas_state.project(state)
    for k in KEYS:state.pop(k,None)
    state.update(deepcopy(world['state']));state['active_world_id']=world['world_id']

def switch(state,world_id):
    if canvas_state.enabled(state):return canvas_state.switch(state,world_id)
    commit(state)
    world=next((w for w in state.get('film_worlds',[]) if w['world_id']==world_id),None)
    if world is None:raise ValueError('Unknown film world')
    load(state,world)

def make_world(metadata,content):
    key,fid,basis=identity(metadata)
    return dict(world_id='world:'+sha256(key.encode()).hexdigest()[:20],film_key=key,film_id=fid,film_title=metadata.get('film_title') or fid or key,identity_basis=basis,state=content,ports=dict(entry=None,exit=None))

def filtered(state,key):
    """显式分区旧项目，保留各电影自己的实例 ID、二维变换与三维手工参数。"""
    s=snapshot(state);keep={i for i in sources(state) if identity(source_metadata(state,i))[0]==key}
    s['selection']=[i for i in s.get('selection',[]) if i in keep];s['scenes']={i:v for i,v in s.get('scenes',{}).items() if i in keep}
    s['extraction']['fragments']={i:f for i,f in s['extraction']['fragments'].items() if f['source_id'] in keep}
    m=s.get('montage');ids=set()
    if m:
        m['fragments']=[f for f in m['fragments'] if f['source_scene_id'] in keep];ids={f['fragment_id'] for f in m['fragments']}
        for rank,f in enumerate(sorted(m['fragments'],key=lambda f:f['layer_order'])):f['layer_order']=rank
        m['connections']=[e for e in m['connections'] if e['from'] in ids and e['to'] in ids]
        attrs=m['authored']['attributes'];attrs.pop('hybrid_project_context',None);attrs.pop('project_fragment_library',None)
        if 'layout_included_ids' in attrs:attrs['layout_included_ids']=[i for i in attrs['layout_included_ids'] if i in ids]
    s['spatial']['nodes']={i:n for i,n in s['spatial']['nodes'].items() if n['source_record_id'] in keep}
    s['spatial']['connections']=[e for e in s['spatial']['connections'] if e.get('from') in ids and e.get('to') in ids]
    t=s.get('translation',{});t['nodes']={i:n for i,n in t.get('nodes',{}).items() if i in ids}
    # 单电影旧装配原样保留；混合装配必须由用户明确重生成，不能把公共边界伪装成各片证据。
    if len({identity(source_metadata(state,i))[0] for i in sources(state)})>1:
        t.pop('architectural_assembly',None);t.pop('generation',None)
        if 'assembly' in t:
            t['assembly']['relationships']={i:e for i,e in t['assembly'].get('relationships',{}).items() if e.get('from') in ids and e.get('to') in ids};t['assembly']['supports']={}
        s['derivatives']={k:dict(status='not_generated',reason='Film-world partition requires explicit architectural regeneration') for k in ('geometry','world','textures')}
    if t:s['translation']=t
    return s

def enable(state):
    if canvas_state.enabled(state):return
    if state.get('film_worlds'):return
    ordered=[]
    for source in list(state.get('selection',[]))+sorted(sources(state)):
        meta=source_metadata(state,source);key=identity(meta)[0]
        if key not in [k for k,_ in ordered]:ordered.append((key,meta))
    state['film_worlds_schema']=SCHEMA;state['film_worlds']=[make_world(meta,filtered(state,key)) for key,meta in ordered]
    if state['film_worlds']:load(state,state['film_worlds'][0])
    commit(state)

def selection(state,ids,store,project_wide=False):
    """Discover 只修改当前电影的选择；其他电影未出现在请求中时保持不变。"""
    if canvas_state.enabled(state):return canvas_state.select(state,ids,store)
    for source in ids:store.add_scene(state,source)
    if 'film_worlds' not in state:
        state['selection']=ids;return
    commit_before=state.get('active_world_id');worlds=state['film_worlds'];groups={}
    for source in ids:
        meta=state['scenes'][source]['metadata'];key=identity(meta)[0];groups.setdefault(key,[]).append(source)
    # 新电影元数据先暂存，提交旧世界时不夹带其素材。
    metas={i:deepcopy(state['scenes'][i]) for i in ids}
    state['scenes']={i:v for i,v in state['scenes'].items() if not worlds or identity(v['metadata'])[0]==next(w['film_key'] for w in worlds if w['world_id']==commit_before)}
    commit(state)
    for key,selected in groups.items():
        w=next((w for w in worlds if w['film_key']==key),None)
        if w is None:
            content=store.empty_state(state['title']);content.pop('film_worlds',None);content.pop('active_world_id',None);content.pop('film_worlds_schema',None);content.pop('world_transitions',None)
            content=snapshot(content);w=make_world(metas[selected[0]]['metadata'],content);worlds.append(w)
        w['state']['selection']=selected
        w['state']['scenes'].update({i:metas[i] for i in selected})
    if worlds:
        current=next((w for w in worlds if w['world_id']==commit_before),worlds[0])
        if project_wide:
            for w in worlds:
                if w['film_key'] not in groups:w['state']['selection']=[]
        elif current['film_key'] not in groups:current['state']['selection']=[]
        load(state,current);commit(state)


def add(state,source_id,store):
    """显式添加空世界，只登记电影身份，不准备蒙太奇或加载三维几何。"""
    if canvas_state.enabled(state):return canvas_state.add(state,store,store.data.record(source_id)['metadata'].get('film_title') or 'Spatial canvas')
    if 'film_worlds' not in state:enable(state)
    commit(state)
    record=store.data.record(source_id);metadata=record['metadata'];key=identity(metadata)[0]
    existing=next((w for w in state['film_worlds'] if w['film_key']==key),None)
    if existing is not None:load(state,existing);return
    world=make_world(metadata,snapshot(store.empty_state(state['title'])))
    world['reference_scene_id']=source_id
    state['film_worlds'].append(world);load(state,world);commit(state)

def remove(state,world_id,confirmation,store):
    """移除需精确确认；整个旧状态仍留在项目修订和撤销记录中。"""
    if canvas_state.enabled(state):return canvas_state.remove(state,world_id,confirmation)
    if confirmation!=world_id:raise ValueError('Confirm the exact film world before removal')
    commit(state);worlds=state.get('film_worlds',[])
    index=next((i for i,w in enumerate(worlds) if w['world_id']==world_id),None)
    if index is None:raise ValueError('Unknown film world')
    active=state.get('active_world_id');worlds.pop(index)
    if not worlds:
        for k in KEYS:state.pop(k,None)
        state.update(snapshot(store.empty_state(state['title'])))
        state['active_world_id']=None;state['world_transitions']=[]
    elif active==world_id:load(state,worlds[min(index,len(worlds)-1)])
    commit(state)


def selection_plan(state,store):
    """只读检查已保存的全项目选择；不把空活动世界误认为全项目没有素材。"""
    import json
    if canvas_state.enabled(state):
        selected=state['project_assets']['selection']
        if not selected:raise ValueError('Select at least one source frame in Discover.')
        active=state['active_canvas_id'];canvas=next(c for c in state['canvases'] if c['canvas_id']==active)
        signature=sha256(json.dumps([active,selected],separators=(',',':')).encode()).hexdigest()
        return dict(mode='canvas',groups=[dict(world_id=active,film_key=None,film_id=None,film_title=canvas['title'],frame_ids=selected,action='use canvas')],selected_count=len(selected),activate_world_id=active,signature=signature,retained_worlds=[])
    selected=list(dict.fromkeys(i for w in state.get('film_worlds',[]) for i in w['state'].get('selection',[]))) if 'film_worlds' in state else list(state.get('selection',[]))
    if not selected:raise ValueError('Select at least one source frame in Discover before choosing a world to extract.')
    groups={};worlds=state.get('film_worlds',[])
    for source in selected:
        meta=store.data.record(source)['metadata'];key=identity(meta)[0]
        if key not in groups:
            existing=next((w for w in worlds if w['film_key']==key),None)
            world=existing or make_world(meta,{})
            groups[key]=dict(world_id=world['world_id'],film_key=key,film_id=world['film_id'],film_title=world['film_title'],frame_ids=[],action='update' if existing else 'create')
        groups[key]['frame_ids'].append(source)
    values=list(groups.values());active=state.get('active_world_id')
    proposed=next((g['world_id'] for g in values if g['world_id']==active),values[0]['world_id'])
    signature=sha256(json.dumps(values,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return dict(groups=values,selected_count=len(selected),activate_world_id=proposed,signature=signature,retained_worlds=[w['film_title'] for w in worlds if w['film_key'] not in groups])

def confirm_selection(state,store,confirmation):
    """确认后仅协调选择和活动世界；保留所有旧切片、二维编辑与三维装配。"""
    plan=selection_plan(state,store)
    if not isinstance(confirmation,dict) or confirmation.get('signature')!=plan['signature']:raise ValueError('Selected-frame world assignments changed. Review the saved selection again.')
    target=confirmation.get('activate_world_id')
    if target not in [g['world_id'] for g in plan['groups']]:raise ValueError('Choose a film world containing selected frames.')
    if canvas_state.enabled(state):return plan
    if 'film_worlds' not in state:
        # 单电影旧项目完整保留；旧混合装配需显式分区，禁止隐式丢弃公共建筑。
        authored={f['source_scene_id'] for f in (state.get('montage') or {}).get('fragments',[])}|{f['source_id'] for f in state.get('extraction',{}).get('fragments',{}).values()}
        keys={identity(source_metadata(state,i))[0] for i in authored}
        if len(keys)>1:raise ValueError('This legacy project has a mixed-film authored composition. Organise its film worlds explicitly before changing assignments; existing architecture is unchanged.')
        old=snapshot(state);state['film_worlds_schema']=SCHEMA;state['film_worlds']=[];state['active_world_id']=None
        if authored:
            source=next(iter(authored));meta=source_metadata(state,source);key=identity(meta)[0]
            old['selection']=[i for i in old.get('selection',[]) if identity(source_metadata(state,i))[0]==key]
            old['scenes']={i:v for i,v in old.get('scenes',{}).items() if identity(v['metadata'])[0]==key}
            w=make_world(meta,old);w['reference_scene_id']=source;state['film_worlds'].append(w);load(state,w)
    else:commit(state)
    for group in plan['groups']:
        w=next((w for w in state['film_worlds'] if w['film_key']==group['film_key']),None)
        if w is None:
            meta=store.data.record(group['frame_ids'][0])['metadata'];w=make_world(meta,snapshot(store.empty_state(state['title'])));state['film_worlds'].append(w)
        w['reference_scene_id']=group['frame_ids'][0]
        w['state']['selection']=list(group['frame_ids'])
        for source in group['frame_ids']:store.add_scene(w['state'],source)
    world=next(w for w in state['film_worlds'] if w['world_id']==target)
    load(state,world);commit(state)
    return plan
