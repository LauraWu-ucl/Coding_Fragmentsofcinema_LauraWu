"""阶段交接只复用现有状态、实例映射与建筑引擎；不另建生成管线。"""
from copy import deepcopy
import translation,assembly

def assessment(state):
    preview=deepcopy(state);nodes=translation.prepare(preview);active=[f for f in (state.get('montage') or {}).get('fragments',[]) if not f['deleted']]
    supported=[];unresolved=[]
    for f in active:
        node=nodes.get(f['fragment_id'])
        if f['assets'].get('mask') and node and node.get('type') in translation.TYPES:supported.append(f['fragment_id'])
        else:unresolved.append(dict(instance_id=f['fragment_id'],name=f['authored']['name'],reason='Segmentation pending: use Extract or keep this as a 2D-only frame' if not f['assets'].get('mask') else 'Assign a geometry rule in Translate'))
    a=state.get('translation',{}).get('architectural_assembly');actual={i['instance_id'] for i in (a or {}).get('instances',[]) if i.get('active',True) and i['node'].get('type')}
    m=state.get('montage') or {};snapshot=dict(fragments=[[f['fragment_id'],f['position'],f['scale'],f['rotation'],f['base_size']] for f in sorted(active,key=lambda f:f['fragment_id'])],connections=m.get('connections',[]))
    generation=state.get('translation',{}).get('generation',{}).get('compose_snapshot')
    return dict(active_world_id=state.get('active_world_id'),selected_frames=len(state.get('selection',[])),active_instances=len(active),supported=supported,unresolved=unresolved,missing=sorted(set(supported)-actual),extra=sorted(actual-set(supported)),has_assembly=bool(a),needs_update=not a or actual!=set(supported) or generation!=snapshot,errors=(a or {}).get('constraints',{}).get('edit_validation',{}).get('errors',[]))

def require_saved_assembly(state):
    report=assessment(state)
    if not report['has_assembly']:raise ValueError('No saved architecture. Continue from Compose to Translate to generate it first.')
    if report['missing'] or report['extra']:raise ValueError('Saved architecture does not match the active Compose instances. Return to Compose and Continue to Translate, then confirm the update.')
    if not report['supported']:raise ValueError('No supported active fragments. Add SAM cutouts and assign geometry rules in Translate.')
    if report['errors']:raise ValueError('Resolve placement conflicts in Translate: '+' · '.join(report['errors']))
    return report

def complete(store,state,target,confirm_update=False,assignment=None):
    """页脚是明确生成操作；旧装配变更必须再次确认，手工与锁定规则仍由原引擎保护。"""
    if target=='extract':
        # 在原子修订内确认全项目来源分配，再切换到真正有素材的电影世界。
        import film_worlds
        if assignment is None:raise ValueError('Confirm selected-frame world assignments before continuing to Extract.')
        film_worlds.confirm_selection(state,store,assignment)
    elif target=='compose':
        if not state['selection'] and not state.get('extraction',{}).get('fragments') and not state.get('montage'):raise ValueError('Select source frames in this film world first.')
        store.prepare_composition(state)
    elif target=='translate':
        translation.prepare(state);report=assessment(state)
        if not report['active_instances']:raise ValueError('Add confirmed fragments as canvas layers in Compose. A library item alone is not a placed instance.')
        if not report['supported']:
            if not any(f['assets'].get('mask') for f in state['montage']['fragments'] if not f['deleted']):raise ValueError('These layers are full frames only. Confirm SAM cutouts in Extract and add them to Compose, or keep the montage as 2D-only.')
            # 未分配规则的切片仍进入 Translate，便于人工指定，不伪造体块。
            return report
        if report['needs_update']:
            if report['has_assembly'] and confirm_update is not True:raise ValueError('Confirm the assembly update first; existing authored geometry has not been replaced.')
            assembly.generate(state,True)
        updated=assessment(state)
        if updated['missing'] or updated['extra']:raise ValueError('Assembly update omitted active instances; no revision saved.')
    elif target=='explore':
        report=require_saved_assembly(state)
        if report['needs_update']:raise ValueError('Compose changed since generation. Use Generate layout from montage in Translate, or return to Compose and Continue to Translate to confirm the update.')
    else:raise ValueError('Unsupported stage completion')
    return assessment(state)
