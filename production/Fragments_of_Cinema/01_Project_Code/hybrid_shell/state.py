"""混合工作流的文件化项目状态；图像引用只读，二维与空间参数分别保存。"""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from threading import RLock
import uuid
# 三维实例参数单独存储，沿用主项目版本与撤销。
import translation
# 组装关系与源片段几何分别校验、共同保存。
import assembly
import film_worlds
import canvas_state

SCHEMA="fragments-of-cinema.project/1.0"

def now():
    return datetime.now(timezone.utc).isoformat()

class RevisionConflict(ValueError):
    pass

class ProjectStore:
    def __init__(self,root,data,studio_request):
        self.root=Path(root)
        self.root.mkdir(parents=True,exist_ok=True)
        self.data=data
        if data is not None:film_worlds.register_films(data.records.values())
        self.studio_request=studio_request
        self.lock=RLock()

    def folder(self,project_id):
        if str(uuid.UUID(project_id))!=project_id:
            raise ValueError("Invalid project ID")
        return self.root/project_id

    def write(self,path,value):
        # 临时文件和原子替换避免中断产生半个项目文件。
        temporary=path.with_suffix(".tmp")
        temporary.write_text(json.dumps(value,ensure_ascii=False,indent=2))
        temporary.replace(path)

    def read(self,project_id):
        return json.loads((self.folder(project_id)/"project.json").read_text())

    def list(self):
        return [dict(project_id=item["project_id"],title=item["state"]["title"],
                     revision=item["revision"],updated_at=item["updated_at"])
                for path in sorted(self.root.glob("*/project.json"))
                for item in [json.loads(path.read_text())]]

    def empty_state(self,title):
        return dict(title=title,selection=[],scenes={},montage=None,
                    extraction=dict(fragments={}),
                    spatial=dict(nodes={},connections=[],status="unmapped"),
                    derivatives=dict(geometry=dict(status="not_generated"),
                                     world=dict(status="not_generated"),
                                     textures=dict(status="not_generated")),
                    provenance=dict(authored_assumptions=[],inference_runs=[]))

    def create(self,title="Untitled research project",multi_film=False,canvas_model=False):
        identity=str(uuid.uuid4())
        folder=self.folder(identity)
        (folder/"revisions").mkdir(parents=True)
        state=self.empty_state(title)
        # 新项目默认支持按来源电影分区；读取旧项目不触发迁移。
        if multi_film:state.update(film_worlds_schema=film_worlds.SCHEMA,film_worlds=[],active_world_id=None,world_transitions=[])
        # 新模型通过显式 API 参数启用，不批量改写现有项目。
        if canvas_model:canvas_state.migrate(state)
        document=dict(schema_version=SCHEMA,project_id=identity,revision=0,
                      created_at=now(),updated_at=now(),state=state,undo_stack=[],redo_stack=[],
                      revision_history=[dict(revision=0,action="create",origin="authored",timestamp=now())])
        self.write(folder/"revisions/00000000.json",dict(state=state))
        self.write(folder/"project.json",document)
        return document

    def add_scene(self,state,identity):
        record=self.data.record(identity,verify_hash=True)
        previous=state["scenes"].get(identity,{})
        state["scenes"][identity]=dict(record_id=identity,provider_scene_id=record["scene_id"],
                                      metadata=record["metadata"],image_reference=record["media"],
                                      masks=previous.get("masks",[]))

    def dependency_signature(self,state):
        # 二维视觉变换不参与几何依赖；仅关系、类型与空间参数会使几何过期。
        spatial=deepcopy(state["spatial"])
        spatial.pop("status",None)
        return hashlib.sha256(json.dumps(spatial,sort_keys=True).encode()).hexdigest()

    def montage_hash(self,montage):
        if montage is None:
            return None
        value=deepcopy(montage)
        value["authored"]["attributes"].pop("hybrid_project_context",None)
        value["authored"]["attributes"].pop("project_fragment_library",None)
        value.pop("asset_bundle",None)
        return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()

    def montage_export(self,document):
        montage=deepcopy(document["state"]["montage"])
        if montage is None:
            raise ValueError("Compose or import a montage first")
        montage["authored"]["attributes"]["hybrid_project_context"]=dict(
            project_id=document["project_id"],base_revision=document["revision"],
            base_montage_hash=self.montage_hash(montage),world_id=document["state"].get("active_world_id"),
            canvas_id=document["state"].get("active_canvas_id"),selected_source_ids=list(document["state"]["selection"]))
        # 动态库与画布图层分离；新提取不会重排或替换任何已有图层。
        if document["state"].get("extraction",{}).get("fragments"):
            montage["authored"]["attributes"]["project_fragment_library"]=self.studio_request(
                "/api/project-fragments",{"project_id":document["project_id"],"include_fullframes":True})
        return montage

    def merge_montage(self,state,montage):
        montage=deepcopy(montage)
        montage.pop("asset_bundle",None)
        montage["authored"]["attributes"].pop("hybrid_project_context",None)
        montage["authored"]["attributes"].pop("project_fragment_library",None)
        previous_signature=self.dependency_signature(state)
        previous=state["spatial"]["nodes"]
        nodes={key:{**deepcopy(node),"active":False,"fragment_ids":[]} for key,node in previous.items()}
        mapping={}
        for fragment in montage["fragments"]:
            identity=fragment["source_scene_id"]
            if identity in self.data.records:
                self.add_scene(state,identity)
            else:
                state["scenes"].setdefault(identity,dict(record_id=identity,provider_scene_id=None,
                    metadata=fragment["source_derived"]["film_provenance"],
                    image_reference=fragment["assets"]["source"],masks=[]))
            if fragment["assets"].get("mask"):
                masks=state["scenes"][identity]["masks"]
                if fragment["assets"]["mask"] not in masks:
                    masks.append(deepcopy(fragment["assets"]["mask"]))
            node_id="scene:"+identity
            mapping[fragment["fragment_id"]]=node_id
            if node_id not in nodes:
                nodes[node_id]=deepcopy(previous.get(node_id,dict(
                    node_id=node_id,source_record_id=identity,fragment_ids=[],
                    architectural_type=None,parameters={},parameter_origins={})))
                nodes[node_id]["fragment_ids"]=[]
                nodes[node_id]["active"]=False
            if not fragment["deleted"]:
                nodes[node_id]["active"]=True
            nodes[node_id]["fragment_ids"].append(fragment["fragment_id"])
        active={f["fragment_id"] for f in montage["fragments"] if not f["deleted"]}
        connections=[{**deepcopy(edge),
                      "from_node":mapping[edge["from"]],"to_node":mapping[edge["to"]],
                      "effective_enabled":edge["enabled"] and edge["from"] in active and edge["to"] in active}
                     for edge in montage["connections"]]
        generation=montage.get("generation",{})
        if generation.get("model"):
            lineage=dict(origin="imported_montage",schema=montage["schema_version"],generation=generation)
            if lineage not in state["provenance"]["inference_runs"]:
                state["provenance"]["inference_runs"].append(deepcopy(lineage))
        state["montage"]=montage
        state["spatial"].update(nodes=nodes,connections=connections)
        if previous_signature!=self.dependency_signature(state):
            state["spatial"]["status"]="needs_mapping" if any(
                n["active"] and n["architectural_type"] is None for n in nodes.values()) else "needs_validation"

    def invalidate(self,state,key,reason):
        derivative=state["derivatives"][key]
        if derivative.get("artifact"):
            derivative["status"]="stale"
        derivative["reason"]=reason

    def import_state(self,payload):
        if payload.get("schema_version")!=SCHEMA:
            raise ValueError("Unsupported project schema")
        imported=deepcopy(payload["state"])
        # 画布导入仍逐份走既有来源、真实 SAM 与装配完整性校验。
        if imported.get("canvas_schema"):
            return self.import_canvas_state(payload,imported)
        # 多世界 JSON 沿用每个单世界的资产和几何验证，不直接信任嵌套状态。
        if 'film_worlds' in imported:
            if imported.get('film_worlds_schema')!=film_worlds.SCHEMA:raise ValueError('Incompatible film-world schema')
            worlds=imported['film_worlds']
            if not isinstance(worlds,list):raise ValueError('Invalid film worlds')
            rebuilt=[]
            for w in worlds:
                if not isinstance(w,dict) or not isinstance(w.get('state'),dict) or 'film_worlds' in w['state']:raise ValueError('Invalid nested world')
                checked=self.import_state({**payload,'state':dict(title=imported['title'],**w['state'])})
                content=film_worlds.snapshot(checked)
                src=film_worlds.sources(content)
                if src:metadata=film_worlds.source_metadata(content,next(iter(src)))
                else:
                    reference=w.get('reference_scene_id')
                    if reference not in self.data.records:raise ValueError('Empty world requires a verified film reference')
                    metadata=self.data.record(reference)['metadata']
                expected=film_worlds.make_world(metadata,content)
                if w.get('reference_scene_id') in self.data.records:expected['reference_scene_id']=w['reference_scene_id']
                if expected['world_id']!=w.get('world_id') or expected['film_key']!=w.get('film_key'):raise ValueError('Film identity mismatch')
                if any(film_worlds.identity(film_worlds.source_metadata(content,i))[0]!=expected['film_key'] for i in src):raise ValueError('Mixed-film world rejected')
                rebuilt.append(expected)
            if len({w['world_id'] for w in rebuilt})!=len(rebuilt):raise ValueError('Duplicate film world')
            state=self.empty_state(imported['title']);state.update(film_worlds_schema=film_worlds.SCHEMA,film_worlds=rebuilt,active_world_id=imported.get('active_world_id'))
            if rebuilt:
                active=next((w for w in rebuilt if w['world_id']==state['active_world_id']),None)
                if active is None:raise ValueError('Unknown active world')
                film_worlds.load(state,active);film_worlds.commit(state)
            return state
        if not isinstance(imported.get("title"),str) or not 1<=len(imported["title"])<=200:
            raise ValueError("Invalid project title")
        state=self.empty_state(imported["title"])
        for identity in self.data.selection_ids({"selected_record_ids":imported["selection"]}) if imported["selection"] else []:
            state["selection"].append(identity)
            self.add_scene(state,identity)
        if imported.get("montage"):
            montage=self.studio_request("/api/validate",imported["montage"])
            self.merge_montage(state,montage)
        # 项目备份只恢复可由本地真实推理记录校验的片段，不信任外来文件路径。
        for fid,fragment in imported.get("extraction",{}).get("fragments",{}).items():
            if fragment.get("source_id") not in state["selection"]:
                self.add_scene(state,fragment["source_id"])
            run=self.extraction.load_run(fragment["run_id"])
            check_state={"selection":[fragment["source_id"]]}
            verified=self.extraction.verified_fragment(check_state,run["project_id"],fragment)
            if fid!=fragment.get("fragment_id") or not fid.startswith("sam:"):
                raise ValueError("Invalid confirmed fragment ID")
            verified.update(fragment_id=fid,created_at=fragment["created_at"])
            state["extraction"]["fragments"][fid]=verified
        # 空间值通过同一验证路径恢复；外部派生几何仍需重新验证。
        for identity,node in imported["spatial"]["nodes"].items():
            if identity not in state["spatial"]["nodes"]:
                source=node["source_record_id"]
                if source not in self.data.records or identity!="scene:"+source:
                    raise ValueError("Spatial node has no verified source")
                self.add_scene(state,source)
                state["spatial"]["nodes"][identity]=dict(node_id=identity,source_record_id=source,
                    fragment_ids=[],active=False,architectural_type=None,parameters={},parameter_origins={})
            for parameter,value in node.get("parameters",{}).items():
                self.set_parameter(state,identity,parameter,value)
            if node.get("architectural_type"):
                self.set_parameter(state,identity,"architectural_type",node["architectural_type"])
        # 导入时重新校验三维参数，来源身份仍从真实蒙太奇实例获取。
        if imported.get("translation"):
            translation.prepare(state)
            for identity,value in imported["translation"]["nodes"].items():
                if identity in state["translation"]["nodes"]:
                    translation.edit(state,{"instance_id":identity,"parameters":value,"generated":True})
            from architectural_engine import SCHEMA as ARCH_SCHEMA, configure, sync, validate_persisted
            if imported['translation'].get('architecture_settings'):configure(state,imported['translation']['architecture_settings'])
            architecture=imported['translation'].get('architectural_assembly')
            if architecture:
                if architecture.get('schema')!=ARCH_SCHEMA or not isinstance(architecture.get('boxes'),list) or len(architecture['boxes'])>5000:raise ValueError('Unsupported architectural assembly')
                known={f['fragment_id'] for f in state['montage']['fragments']}
                if any(i.get('instance_id') not in known for i in architecture.get('instances',[])):raise ValueError('Unknown assembly source instance')
                validate_persisted(architecture,state);state['translation']['architectural_assembly']=deepcopy(architecture);sync(state)
            # JSON 往返保留生成快照和保护标志，不把导入操作误判为新的手工拖动。
            generation=imported['translation'].get('generation')
            if generation is not None:
                if not isinstance(generation,dict) or not isinstance(generation.get('compose_snapshot'),dict):raise ValueError('Invalid generation snapshot')
                state['translation']['generation']=deepcopy(generation)
            if imported["translation"].get("assembly"):
                assembly.apply(state,imported["translation"]["assembly"])
        provenance=imported.get("provenance",state["provenance"])
        if not isinstance(provenance,dict) or not isinstance(provenance.get("authored_assumptions"),list) or not isinstance(provenance.get("inference_runs"),list):
            raise ValueError("Invalid provenance state")
        state["provenance"]=deepcopy(provenance)
        derivatives=imported.get("derivatives",state["derivatives"])
        for key in ("geometry","world","textures"):
            value=derivatives.get(key)
            if not isinstance(value,dict) or value.get("status") not in ("not_generated","stale","needs_validation","validated"):
                raise ValueError("Invalid derivative state")
            state["derivatives"][key]=deepcopy(value)
            if value.get("artifact"):
                state["derivatives"][key]["status"]="needs_validation"
        state["provenance"]["imported_project"]=dict(project_id=payload.get("project_id"),
            revision=payload.get("revision"),revision_history=deepcopy(payload.get("revision_history",[])))
        return state

    def import_canvas_state(self,payload,imported):
        """共享资产校验一次；独立画布复用原单空间导入引擎。"""
        canvas_state.validate_envelope(imported)
        assets=imported['project_assets'];base=self.empty_state(imported['title'])
        base.update(selection=assets['selection'],extraction={'fragments':assets['fragments']})
        checked=self.import_state({**payload,'state':base})
        if checked['extraction']['fragments']:
            # 先恢复真实 SAM 媒体注册，再验证跨画布实例；此阶段不写入项目文件。
            self.studio_request('/api/project-fragments',{'project_id':payload['project_id'],'confirmed_fragments':checked['extraction']['fragments']})
        for identity,record in assets['sources'].items():
            if identity in self.data.records:
                self.add_scene(checked,identity)
                if record.get('image_reference',{}).get('sha256')!=checked['scenes'][identity]['image_reference']['sha256']:raise ValueError('Shared source integrity mismatch')
        canvases=[]
        for canvas in imported['canvases']:
            canvas_state.validate_montage(imported,canvas['state'].get('montage'))
            content={**self.empty_state(imported['title']),**canvas['state'],'selection':assets['selection']}
            restored=self.import_state({**payload,'state':content})
            for identity,record in restored['scenes'].items():checked['scenes'].setdefault(identity,record)
            canvases.append({**deepcopy(canvas),'state':canvas_state.local(restored)})
        if set(assets['sources'])-set(checked['scenes']):raise ValueError('Shared source has no verifiable image reference')
        state=self.empty_state(imported['title'])
        state.update(canvas_schema=canvas_state.SCHEMA,project_assets=dict(selection=deepcopy(assets['selection']),sources=checked['scenes'],fragments=checked['extraction']['fragments'],mask_evidence=deepcopy(assets['mask_evidence'])),canvases=canvases,active_canvas_id=imported['active_canvas_id'])
        if imported.get('canvas_migration'):state['canvas_migration']=deepcopy(imported['canvas_migration'])
        canvas_state.project(state);return state

    def prepare_composition(self,state):
        """只从当前选择补充全帧，保留已编辑图层、真实掩膜和显式连接。"""
        selected=state['selection'];montage=deepcopy(state['montage'])
        keys=('position','scale','rotation','layer_order','deleted','authored')
        def snapshot(fragment):
            value={k:deepcopy(fragment[k]) for k in keys}
            value['authored']['attributes'].pop('workflow_initial',None)
            return value
        if montage:
            connected={e[end] for e in montage['connections'] for end in ('from','to')}
            kept=[]
            for f in montage['fragments']:
                seed=f['authored']['attributes'].get('workflow_initial')
                untouched=seed is not None and snapshot(f)==seed
                if f['source_scene_id'] not in selected and untouched and not f['assets'].get('mask') and f['fragment_id'] not in connected and not f['fragment_id'].startswith('instance:'):
                    continue
                kept.append((f,untouched))
            ordered=sorted(kept,key=lambda pair:pair[0]['layer_order'])
            for rank,(f,untouched) in enumerate(ordered):
                f['layer_order']=rank
                if untouched:f['authored']['attributes']['workflow_initial']=snapshot(f)
            montage['fragments']=[f for f,_ in kept]
        present={f['source_scene_id'] for f in montage['fragments']} if montage else set()
        # 已有独立画布只更新共享库，Discover 换片不能自动往作者画布塞入全帧。
        # 首次初始化仍沿用既有全帧入口；之后由用户显式 Add layer。
        missing=[] if canvas_state.enabled(state) and montage is not None else [identity for identity in selected if identity not in present]
        if missing:
            additions=self.studio_request('/api/import/selection',{'selected_record_ids':missing})
            if not montage:montage=deepcopy(additions);montage['fragments']=[]
            montage['schema_version']=additions['schema_version']
            montage.pop('asset_bundle',None)
            for f in additions['fragments']:
                f['layer_order']=len(montage['fragments'])
                f['authored']['attributes']['workflow_initial']=snapshot(f)
                montage['fragments'].append(f)
                included=montage['authored']['attributes'].get('layout_included_ids')
                if isinstance(included,list):included.append(f['fragment_id'])
        if not montage or not montage['fragments']:
            state['montage']=None
            state['spatial']['connections']=[]
            state['spatial']['status']='unmapped'
            for node in state['spatial']['nodes'].values():node.update(active=False,fragment_ids=[])
            return
        self.merge_montage(state,self.studio_request('/api/validate',montage))

    def set_parameter(self,state,node_id,parameter,value):
        node=state["spatial"]["nodes"].get(node_id)
        if node is None:
            raise ValueError("Unknown spatial node")
        if parameter=="architectural_type":
            if value not in (None,"room","corridor","doorway","staircase"):
                raise ValueError("Unsupported architectural type")
            node[parameter]=value
        else:
            bounds={"width":(.25,100),"height":(.25,100),"elevation":(-100,100),"floor":(-20,20)}
            if parameter not in bounds or type(value) not in (float,int):
                raise ValueError("Unknown or nonnumeric spatial parameter")
            lower,upper=bounds[parameter]
            if not lower<=value<=upper or parameter=="floor" and type(value) is not int:
                raise ValueError("Spatial value outside the supported range")
            node["parameters"][parameter]=value
        node["parameter_origins"][parameter]="authored"
        state["spatial"]["status"]="needs_validation"

    def update(self,project_id,revision,action,payload,canvas_id=None):
        with self.lock:
            current=self.read(project_id)
            if current["revision"]!=revision:
                raise RevisionConflict("Project changed in another tab. Reload before applying this edit.")
            # 在同一保存锁中复核来源画布，防止旧 iframe 把编辑写进另一个空间。
            if canvas_id is not None and canvas_state.identity(current["state"],project_id)!=canvas_id:
                raise RevisionConflict("The active canvas changed. Reload the intended canvas; no edits were saved.")
            state=deepcopy(current["state"])
            before=self.dependency_signature(state)
            old_montage=state["montage"]
            if action in ("undo","redo"):
                source="undo_stack" if action=="undo" else "redo_stack"
                target="redo_stack" if action=="undo" else "undo_stack"
                if not current[source]:
                    raise ValueError("No revision available")
                version=current[source].pop()
                current[target].append(current["revision"])
                state=json.loads((self.folder(project_id)/"revisions"/f"{version:08d}.json").read_text())["state"]
            else:
                if action=="migrate_canvases":
                    # 单一修订保存迁移；撤销回到未迁移状态，原修订文件不改写。
                    canvas_state.migrate(state)
                elif action=="add_canvas":
                    if not canvas_state.enabled(state):raise ValueError('Migrate the project to spatial canvases first')
                    canvas_state.add(state,self,payload.get('title','Spatial canvas'))
                elif action=="switch_canvas":
                    if not canvas_state.enabled(state):raise ValueError('Migrate the project to spatial canvases first')
                    canvas_state.switch(state,payload.get('canvas_id'))
                elif action=="remove_canvas":
                    if not canvas_state.enabled(state):raise ValueError('Migrate the project to spatial canvases first')
                    canvas_state.remove(state,payload.get('canvas_id'),payload.get('confirm_canvas_id'))
                elif action=="reorder_canvases":
                    ids=payload.get('canvas_ids')
                    if not canvas_state.enabled(state) or not isinstance(ids,list) or len(ids)!=len(state['canvases']) or set(ids)!={c['canvas_id'] for c in state['canvases']}:raise ValueError('Invalid canvas order')
                    canvas_state.commit(state);state['canvases'].sort(key=lambda c:ids.index(c['canvas_id']));canvas_state.project(state)
                elif action=="rename_canvas":
                    if not canvas_state.enabled(state):raise ValueError('Spatial canvas project required')
                    title=payload.get('title','').strip();identity=payload.get('canvas_id')
                    if not 1<=len(title)<=200:raise ValueError('Canvas title must contain 1–200 characters')
                    canvas_state.commit(state);canvas=next((c for c in state['canvases'] if c['canvas_id']==identity),None)
                    if canvas is None:raise ValueError('Unknown spatial canvas')
                    canvas['title']=title
                    if canvas['state'].get('montage'):canvas['state']['montage']['title']=title
                    canvas_state.project(state)
                elif action=="rename":
                    title=payload["title"].strip()
                    if not 1<=len(title)<=200:
                        raise ValueError("Title must contain 1–200 characters")
                    state["title"]=title
                elif action=="set_selection":
                    ids=payload.get('selected_record_ids')
                    if not isinstance(ids,list) or len(ids)>400 or any(not isinstance(i,str) or i not in self.data.records for i in ids) or len(ids)!=len(set(ids)):
                        raise ValueError('Selection must contain unique known scene IDs')
                    film_worlds.selection(state,ids,self,payload.get('scope')=='project')
                elif action=="enable_film_worlds":
                    film_worlds.enable(state)
                elif action=="add_world":
                    film_worlds.add(state,payload.get('source_id'),self)
                elif action=="remove_world":
                    film_worlds.remove(state,payload.get('world_id'),payload.get('confirm_world_id'),self)
                elif action=="switch_world":
                    film_worlds.switch(state,payload.get('world_id'))
                elif action=="reorder_worlds":
                    ids=payload.get('world_ids')
                    if not isinstance(ids,list) or len(ids)!=len(state.get('film_worlds',[])) or set(ids)!={w['world_id'] for w in state['film_worlds']}:raise ValueError('Invalid world order')
                    if canvas_state.enabled(state):
                        state['canvases'].sort(key=lambda c:ids.index(c['canvas_id']));canvas_state.project(state)
                    else:state['film_worlds']=sorted(state['film_worlds'],key=lambda w:ids.index(w['world_id']))
                elif action=="confirm_sam_fragment":
                    # 确认必须引用服务端真实推理记录；与二维蒙太奇完全独立保存。
                    fragment=self.extraction.verified_fragment(state,project_id,payload)
                    fragments=state.setdefault("extraction",{"fragments":{}})["fragments"]
                    if any(f["run_id"]==fragment["run_id"] and f["candidate_index"]==fragment["candidate_index"] for f in fragments.values()):
                        raise ValueError("This candidate is already saved; use new prompts for another fragment")
                    fragments[fragment["fragment_id"]]=fragment
                elif action=="prepare_compose":
                    self.prepare_composition(state)
                    if state==current['state']:return current
                elif action=="import_selection":
                    identities=self.data.selection_ids(payload)
                    film_worlds.selection(state,identities,self)
                    # 已有蒙太奇独立保留，Compose 是明确的替换操作。
                elif action=="compose_fullframes":
                    if not state["selection"]:
                        raise ValueError("Import an archive selection first")
                    montage=self.studio_request("/api/import/selection",{"selected_record_ids":state["selection"]})
                    self.merge_montage(state,montage)
                elif action=="import_montage":
                    montage=self.studio_request("/api/validate",payload)
                    if canvas_state.enabled(state):canvas_state.validate_montage(state,montage)
                    context=montage["authored"]["attributes"].get("hybrid_project_context")
                    if context and (context.get("project_id")!=project_id or
                                    context.get("base_montage_hash")!=self.montage_hash(state["montage"]) or context.get("world_id")!=state.get("active_world_id") or context.get("canvas_id")!=state.get("active_canvas_id")):
                        raise RevisionConflict("The 2D montage changed since this file was exported. Export the current montage before continuing.")
                    self.merge_montage(state,montage)
                elif action=="import_project":
                    state=self.import_state(payload)
                elif action=="complete_stage":
                    # 保存与阶段前置条件检查处于同一修订锁，失败不写半成品。
                    import workflow
                    if payload.get('world_id')!=state.get('active_world_id'):raise RevisionConflict('Film world changed. Reload the current world before continuing.')
                    workflow.complete(self,state,payload.get('target'),payload.get('confirm_update') is True,payload.get('assignment'))
                elif action=="prepare_translation":
                    translation.prepare(state)
                    if state==current['state']:return current
                elif action=="edit_translation":
                    # 一次修订原子保存所有已修改实例，冲突时全部保留在浏览器。
                    edits=payload.get("edits",[payload])
                    if not isinstance(edits,list) or not 0<=len(edits)<=400:raise ValueError("Invalid 3D edits")
                    for edit in edits:translation.edit(state,edit)
                    if payload.get('assembly') is not None:assembly.apply(state,payload['assembly'])
                elif action=="apply_spatial_intent":
                    # 批准提案复用同一修订锁、撤销栈和画布提交，不接受客户端几何。
                    self.spatial_intent.apply_to_state(state,project_id,revision,payload)
                elif action=="generate_assembly":
                    # 只有明确的重生成动作可以覆盖手工三维布局。
                    from architectural_engine import configure
                    if 'settings' in payload:configure(state,payload['settings'])
                    assembly.generate(state,payload.get('replace_manual'))
                elif action=="assembly_relation":
                    assembly.add_relation(state,payload)
                elif action=="assembly_landing":
                    assembly.add_landing(state,payload['instance_id'])
                elif action=="spatial_parameter":
                    self.set_parameter(state,payload["node_id"],payload["parameter"],payload["value"])
                else:
                    raise ValueError("Unknown project action")
                current["undo_stack"].append(current["revision"])
                current["redo_stack"]=[]
            if action not in ("undo","redo","switch_world","reorder_worlds","enable_film_worlds","add_world","remove_world","migrate_canvases","add_canvas","switch_canvas","remove_canvas","reorder_canvases"):
                if before!=self.dependency_signature(state):
                    self.invalidate(state,"geometry","Spatial nodes, parameters or connections changed")
                    self.invalidate(state,"world","Spatial state changed")
                if old_montage!=state["montage"]:
                    self.invalidate(state,"textures","Montage assets or composition changed")
            # 每次版本保存同步几何配方；手工编辑不会触发重新规划或改动其他实例。
            from architectural_engine import sync
            # 迁移的撤销/重做仅恢复结构，不能顺便重算已有装配或修订戳。
            restoring_canvas_model=action in ('undo','redo') and canvas_state.enabled(state)!=canvas_state.enabled(current['state'])
            architecture=sync(state) if not restoring_canvas_model and action not in ('switch_world','reorder_worlds','enable_film_worlds','rename','add_world','remove_world','migrate_canvases','add_canvas','switch_canvas','remove_canvas','reorder_canvases','rename_canvas') else None
            if architecture:architecture['source_revision']=current['revision']+1
            film_worlds.commit(state)
            number=current["revision"]+1
            current.update(state=state,revision=number,updated_at=now())
            current["revision_history"].append(dict(revision=number,action=action,
                                                     origin="authored",timestamp=now()))
            self.write(self.folder(project_id)/"revisions"/f"{number:08d}.json",dict(state=state))
            self.write(self.folder(project_id)/"project.json",current)
            return current
