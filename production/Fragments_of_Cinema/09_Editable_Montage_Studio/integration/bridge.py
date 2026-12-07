"""档案选择与原编辑器的薄适配层；原始图片只读，新增掩膜单独保存。"""
import base64
from copy import deepcopy
import hashlib
from io import BytesIO
import json
import math
import uuid
from pathlib import Path
import sys
from threading import RLock
from PIL import Image

STUDIO = Path(__file__).resolve().parents[1]
PROJECT = STUDIO.parent
sys.path.insert(0,str(STUDIO))
sys.path.insert(0,str(PROJECT/"01_Project_Code"))
import engine as legacy
from project_data import ProjectData

DATA = ProjectData()
LOCK = RLock()
SCHEMA = "fragments-of-cinema.montage/1.1"
ORIGINAL_VALIDATE = legacy.validate
ORIGINAL_ASSET_PATH = legacy.asset_path
ORIGINALS = {}
VARIANTS = {}
PATHS = {}
MASK_ROOT = PROJECT/"04_Model_Assets/Panoramas_400/manual_masks"
MASK_ROOT.mkdir(parents=True,exist_ok=True)

def register(record_id, mask_bytes=None, persist=False):
    record = DATA.record(record_id,verify_hash=True)
    metadata, media = record["metadata"],record["media"]
    fid = "archive:"+record_id
    source = dict(url="/api/archive-image/"+record_id,sha256=media["sha256"],
                  size=[media["width"],media["height"]],original_path=media["image_path"])
    PATHS[source["url"]] = Path(media["image_path"])
    assets = dict(source=source,mask=None,cutout=deepcopy(source))
    segmentation = dict(status="pending",method="Not segmented",prompt=None)
    if mask_bytes is not None:
        # 上传掩膜须与原图同尺寸；保留全幅坐标，避免改变已有位置和缩放。
        with Image.open(BytesIO(mask_bytes)) as image:
            if image.format!="PNG" or image.mode not in ("L","1") or list(image.size)!=source["size"]:
                raise ValueError("Mask must be a grayscale PNG with the original image dimensions")
            image.load()
            mask=image.convert("L")
        coverage=sum(value*count for value,count in enumerate(mask.histogram()))/(255*mask.width*mask.height)
        if not .001<coverage<.99:
            raise ValueError("Mask must contain a useful foreground and transparent background")
        digest=hashlib.sha256(mask_bytes).hexdigest()
        folder=MASK_ROOT/hashlib.sha256(record_id.encode()).hexdigest()[:20]/digest
        folder.mkdir(parents=True,exist_ok=True)
        mask_path=folder/"mask.png"
        with Image.open(media["image_path"]) as image:
            cutout=image.convert("RGBA")
            cutout.putalpha(mask)
            stream=BytesIO();cutout.save(stream,format="PNG");cutout_bytes=stream.getvalue()
        cutout_path=folder/"cutout.png"
        if persist:
            mask_path.write_bytes(mask_bytes);cutout_path.write_bytes(cutout_bytes)
            (folder/"record.json").write_text(json.dumps(dict(record_id=record_id,source_sha256=media["sha256"]),indent=2))
        for role,path,binary in [("mask",mask_path,mask_bytes),("cutout",cutout_path,cutout_bytes)]:
            url="/api/derived/"+folder.parent.name+"/"+digest+"/"+path.name
            assets[role]=dict(url=url,sha256=hashlib.sha256(binary).hexdigest(),size=source["size"],original_path=str(path))
            PATHS[url]=path
        segmentation=dict(status="mask_added",method="Human-supplied mask; no new SAM inference",
                          prompt=None,coverage=coverage,source_sha256=media["sha256"],mask_sha256=digest)
    node=dict(fragment_id=fid,source_scene_id=record_id,architectural_category="scene",
              base_size=source["size"],assets=assets,
              source_derived=dict(image_id=record_id,source_record_id=record_id,
                                  film_provenance={**metadata,"source_page":metadata["source_url"]},
                                  segmentation=segmentation))
    VARIANTS.setdefault(fid,{})[assets["cutout"]["sha256"]]=node
    ORIGINALS.setdefault(fid,node)
    legacy.BY_ID[fid]=node
    return node

# 仅此集成进程扩展注册表，7882 的原进程和源文件不受影响。
for identity in DATA.records:
    register(identity)
for saved in MASK_ROOT.glob("*/*/record.json"):
    info=json.loads(saved.read_text())
    if info["record_id"] in DATA.records and info["source_sha256"]==DATA.media[info["record_id"]]["sha256"]:
        register(info["record_id"],(saved.parent/"mask.png").read_bytes())

def project_fragments(project_id, include_fullframes=False, confirmed_fragments=None):
    """只读当前项目确认记录；直接引用既有 SAM 文件，不复制媒体、不加载模型。"""
    if not isinstance(project_id,str) or str(uuid.UUID(project_id))!=project_id:
        raise ValueError("Invalid project ID")
    sys.path.insert(0,str(PROJECT/"01_Project_Code/hybrid_shell"))
    from sam_extraction import ExtractionService
    service=ExtractionService(DATA,PROJECT/"04_Model_Assets/Panoramas_400/SAM_Extraction")
    # JSON 恢复时可先登记已验证目录，避免要求先写入项目才能校验图层的循环。
    # 传入记录仍逐条验证真实推理、源图和 PNG 哈希，不接受客户端文件路径。
    if confirmed_fragments is not None:
        if not isinstance(confirmed_fragments,dict) or len(confirmed_fragments)>2000 or include_fullframes:raise ValueError('Invalid confirmed fragment catalog')
        document={'state':{'selection':[],'extraction':{'fragments':confirmed_fragments}}}
    else:document=json.loads((PROJECT/"05_Exports/Hybrid_Projects"/project_id/"project.json").read_text())
    # 新模型从共享目录读切片；旧项目继续使用既有顶层提取记录。
    state=document['state'];catalog=state.get('project_assets') if state.get('canvas_schema')=='fragments-of-cinema.canvases/1' else None
    selected=catalog['selection'] if catalog is not None else state['selection']
    fragments=catalog['fragments'] if catalog is not None else state.get('extraction',{}).get('fragments',{})
    result=[]
    for fid,fragment in fragments.items():
        if fid!=fragment.get("fragment_id") or not fid.startswith("sam:") or str(uuid.UUID(fid[4:]))!=fid[4:]:
            raise ValueError("Invalid confirmed fragment identity")
        run=service.load_run(fragment["run_id"])
        # 已导入项目仍引用原推理的真实出处；校验哈希、名称和类别。
        verified=service.verified_fragment({"selection":[fragment["source_id"]]},run["project_id"],fragment)
        source=deepcopy(ORIGINALS["archive:"+fragment["source_id"]]["assets"]["source"])
        assets={"source":source}
        for role in ("mask","cutout"):
            path=service.asset(fragment["run_id"],fragment["candidate_index"],role+".png")
            with Image.open(path) as image:size=list(image.size)
            url=f'/api/derived/sam/{fragment["run_id"]}/{fragment["candidate_index"]}/{role}.png'
            PATHS[url]=path
            assets[role]=dict(url=url,sha256=verified["mask"][role+"_sha256"],size=size,original_path=str(path))
        node=dict(fragment_id=fid,source_scene_id=fragment["source_id"],
            architectural_category=verified["category"],base_size=assets["cutout"]["size"],assets=assets,
            source_derived=dict(image_id=fragment["source_id"],source_record_id=fragment["source_id"],
                film_provenance={**verified["source_provenance"],"source_page":verified["source_provenance"]["source_url"]},
                segmentation=dict(status="confirmed_sam",method="Interactive SAM; explicitly confirmed cutout",
                    run_id=fragment["run_id"],prompt=verified["prompts"],model=verified["model"],
                    coverage=verified["mask"]["coverage"],crop_bbox=verified["mask"]["crop_bbox"],
                    mask_sha256=verified["mask"]["mask_sha256"])),
            position=dict(x=1200,y=720),scale=dict(x=1,y=1),rotation=0,layer_order=0,deleted=False,
            authored=dict(name=verified["name"],architectural_category=verified["category"],notes="",attributes={}),
            arrangement=dict(origin="Confirmed project SAM library asset; not yet placed"))
        ORIGINALS[fid]=node;VARIANTS.setdefault(fid,{})[assets["cutout"]["sha256"]]=node
        # 历史素材不删除；用明确状态与当前 Discover 选择区分，界面可据此筛选。
        node['authored']['attributes']['source_selection_status']='selected' if fragment['source_id'] in selected else 'historical'
        legacy.BY_ID[fid]=node;result.append(node)
    if include_fullframes:
        # 原帧是可选库素材；即使画布只保留切片，也可再次显式添加全帧。
        for identity in selected:
            node=deepcopy(ORIGINALS["archive:"+identity])
            node.update(position=dict(x=1200,y=720),rotation=0,scale=dict(x=1,y=1),layer_order=0,deleted=False,
                authored=dict(name=node["source_derived"]["film_provenance"]["film_title"],
                    architectural_category="scene",notes="",attributes={}),
                arrangement=dict(origin="Optional current-project full frame"))
            result.append(node)
    return result

def restore_sam_asset(identity):
    # 服务重启后按需恢复只读注册；不另建项目库，也不相信客户端路径。
    if identity not in ORIGINALS and identity.startswith("sam:"):
        for file in (PROJECT/"05_Exports/Hybrid_Projects").glob("*/project.json"):
            document=json.loads(file.read_text())
            state=document['state'];catalog=state.get('project_assets')
            fragments=catalog['fragments'] if state.get('canvas_schema')=='fragments-of-cinema.canvases/1' else state.get('extraction',{}).get('fragments',{})
            if identity in fragments:
                project_fragments(document["project_id"]);return
            # 旧电影分区中的历史掩膜也可只读恢复；不改写或迁移该项目。
            for world in state.get('film_worlds',[]):
                fragments=world['state'].get('extraction',{}).get('fragments',{})
                if identity in fragments:
                    project_fragments(document['project_id'],confirmed_fragments={identity:fragments[identity]});return

def asset_path(asset):
    return PATHS[asset["url"]] if asset["url"] in PATHS else ORIGINAL_ASSET_PATH(asset)
legacy.asset_path=asset_path

def library_id(fragment):
    """图层实例保存原片段 ID，来源和掩膜仍由只读清单验证。"""
    authored=fragment.get("authored",{})
    if not isinstance(authored,dict) or not isinstance(authored.get("attributes",{}),dict):
        raise ValueError("Invalid instance authorship metadata")
    value=authored.get("attributes",{}).get("library_fragment_id",fragment["fragment_id"])
    if not isinstance(value,str) or not 1<=len(value)<=300:
        raise ValueError("Invalid library fragment identity")
    return value

def register_instance(fragment):
    fid=fragment["fragment_id"]
    base=library_id(fragment)
    restore_sam_asset(base)
    if base==fid:
        return
    if not isinstance(fid,str) or not fid.startswith("instance:") or str(uuid.UUID(fid[9:]))!=fid[9:]:
        raise ValueError("Invalid stable instance ID")
    # 只允许实例指向真实基底，不允许别名链或任意文件路径。
    if base not in ORIGINALS and base not in {f["fragment_id"] for f in legacy.CATALOG}:
        raise ValueError("Instance must reference a verified library fragment")
    if base in VARIANTS:
        variants={sha:{**node,"fragment_id":fid} for sha,node in VARIANTS[base].items()}
        VARIANTS[fid]=variants
        node=variants.get(fragment["assets"]["cutout"]["sha256"])
        if node is None:
            raise ValueError("Instance mask revision unavailable")
    else:
        node={**next(f for f in legacy.CATALOG if f["fragment_id"]==base),"fragment_id":fid}
    legacy.BY_ID[fid]=node

def validate(document):
    if not isinstance(document,dict):
        raise ValueError("Expected montage object")
    if document.get("schema_version")==legacy.SCHEMA:
        # 完整保留旧七片段文档和便携字节的验证。
        return ORIGINAL_VALIDATE(document)
    if document.get("schema_version")!=SCHEMA:
        raise ValueError("Unsupported montage schema")
    fragments=document.get("fragments")
    if not isinstance(fragments,list) or not 1<=len(fragments)<=400:
        raise ValueError("Expected 1–400 scene elements")
    ids=set();orders=set()
    for fragment in fragments:
        if not isinstance(fragment,dict):
            raise ValueError("Invalid layer document")
        fid=fragment["fragment_id"]
        register_instance(fragment)
        if fid in ids:
            raise ValueError("Duplicate fragment ID")
        ids.add(fid)
        if fid in VARIANTS:
            canonical=VARIANTS[fid].get(fragment["assets"]["cutout"]["sha256"])
            if canonical is None:
                raise ValueError("Mask revision unavailable; keep this project's analysis files")
            legacy.BY_ID[fid]=canonical
        elif fid not in legacy.BY_ID:
            raise ValueError("Unknown scene or fragment")
        order=fragment["layer_order"]
        if type(order) is not int or not 0<=order<len(fragments) or order in orders:
            raise ValueError("Invalid layer order")
        orders.add(order)
        if fid in VARIANTS:
            for asset in fragment["assets"].values():
                if asset is not None and not asset_path(asset).is_file():
                    raise ValueError("Local source or mask is missing; original project remains unchanged")
        # 复用原验证器检查每个片段的变换、来源和编辑状态。
        proxy={**document,"schema_version":legacy.SCHEMA,
               "fragments":[{**fragment,"layer_order":0}],"connections":[]}
        proxy.pop("asset_bundle",None)
        ORIGINAL_VALIDATE(proxy)
    pairs=set();edge_ids=set()
    for edge in document["connections"]:
        pair=tuple(sorted([edge["from"],edge["to"]]))
        if edge["from"] not in ids or edge["to"] not in ids or edge["from"]==edge["to"] or pair in pairs:
            raise ValueError("Invalid connection endpoints")
        if not isinstance(edge["id"],str) or edge["id"] in edge_ids or edge["origin"]!="authored" or edge["kind"] not in ("passage","adjacency","threshold","sightline") or type(edge["enabled"]) is not bool or not isinstance(edge["attributes"],dict):
            raise ValueError("Invalid connection")
        pairs.add(pair);edge_ids.add(edge["id"])
    if len(pairs)>100:
        raise ValueError("Too many connections")
    # 新格式使用经哈希核对的本机资产引用，避免把 400 张原图重复嵌入 JSON。
    if document.get("asset_bundle"):
        raise ValueError("Version 1.1 uses verified local references; embedded bundles are only supported by 1.0")
    return document
legacy.validate=validate

def import_selection(selection):
    ids=DATA.selection_ids(selection)
    document=legacy.generate()
    document.update(schema_version=SCHEMA,title="Archive selection",fragments=[],connections=[])
    document["generation"].update(query="Archive selection",inference="Ordered archive selection; authored initial grid",
                                  model=None,layout="Authored grid preserving archive selection order")
    document["archive_selection"]=dict(record_ids=ids,source_sha256=DATA.index_sha256)
    columns=max(1,math.ceil(math.sqrt(len(ids)*1.6)))
    rows=math.ceil(len(ids)/columns)
    for n,record_id in enumerate(ids):
        DATA.record(record_id,verify_hash=True)
        node=deepcopy(ORIGINALS["archive:"+record_id])
        width,height=node["base_size"]
        cell_w,cell_h=2400/columns,1440/rows
        factor=min(cell_w*.85/width,cell_h*.8/height)
        node.update(position=dict(x=(n%columns+.5)*cell_w,y=(n//columns+.5)*cell_h),rotation=0,
                    scale=dict(x=factor,y=factor),layer_order=n,deleted=False,
                    authored=dict(name=node["source_derived"]["film_provenance"]["film_title"],
                                  notes="",architectural_category="scene",attributes={}),
                    arrangement=dict(origin="Archive selection order; segmentation pending",selection_order=n+1))
        document["fragments"].append(node)
    return validate(document)

def attach_mask(payload):
    document=deepcopy(validate(payload["project"]))
    if document["schema_version"]!=SCHEMA:
        raise ValueError("Mask attachment currently supports imported archive scenes")
    fragment=next((f for f in document["fragments"] if f["fragment_id"]==payload["fragment_id"]),None)
    if fragment is None or library_id(fragment) not in ORIGINALS:
        raise ValueError("Select an imported archive scene")
    uri=payload["mask"]
    if not isinstance(uri,str) or not uri.startswith("data:image/png;base64,"):
        raise ValueError("Provide a grayscale PNG mask")
    binary=base64.b64decode(uri.split(",",1)[1],validate=True)
    node=register(fragment["source_scene_id"],binary,persist=True)
    # 更新资产和来源中的分割记录，保留 ID、变换、层次、作者编辑和连接。
    for key in ["assets","source_derived"]:
        fragment[key]=deepcopy(node[key])
    return validate(document)

def arrange_project(payload):
    """只重排当前项目明确选中的元素；未参与元素、来源与连接全部保留。"""
    document=deepcopy(validate(payload["project"]))
    query=payload.get("query","").strip()
    rule=payload.get("rule")
    seed=payload.get("seed")
    count=payload.get("count")
    ids=payload.get("fragment_ids")
    if not 1<=len(query)<=300:
        raise ValueError("Enter a concept or study note between 1 and 300 characters")
    if rule not in ("isolation","openness","tension","fragmentation"):
        raise ValueError("Unknown authored layout rule")
    if type(seed) is not int or not 0<=seed<=999999:
        raise ValueError("Seed must be an integer from 0 to 999999")
    active={f["fragment_id"]:f for f in document["fragments"] if not f["deleted"]}
    if not isinstance(ids,list) or not ids or any(not isinstance(fid,str) or fid not in active for fid in ids) or len(ids)!=len(set(ids)):
        raise ValueError("Choose eligible elements from the active project only")
    if type(count) is not int or not 1<=count<=len(ids):
        raise ValueError("Pieces must be between 1 and the current eligible count")
    pool=sorted((active[fid] for fid in ids),key=lambda f:f["layer_order"])
    sample_ids={f["fragment_id"] for f in legacy.CATALOG}
    sample_only=all(library_id(f) in sample_ids for f in pool)
    scores={}
    if sample_only:
        # 现有 CLIP 缓存仅覆盖已审核样例，排序范围严格限定在项目所选元素。
        scores,inference=legacy.clip_scores(query)
        pool.sort(key=lambda f:(-scores[library_id(f)],f["layer_order"]))
        selection_method="CLIP ranking within eligible reviewed samples"
    else:
        inference="No CLIP ranking for this pool; concept saved as a study note"
        selection_method="Eligible project elements in layer order"
    chosen=pool[:count]
    inputs=[dict(image_id=f["fragment_id"],label=f["architectural_category"],
                 prompt=f["source_derived"]["segmentation"].get("prompt"),
                 rank=n+1,cutout=str(asset_path(f["assets"]["cutout"])))
            for n,f in enumerate(chosen)]
    graph=legacy.build_spatial_graph(inputs,seed,rule,0)
    nodes={node["image_id"]:node for node in graph["nodes"]}
    canvas=document["canvas"]
    for fragment in chosen:
        node=nodes[fragment["fragment_id"]]
        width=node["scale"][0]*canvas["width"]
        height=node["scale"][1]*canvas["height"]
        fragment["position"]=dict(x=round(node["xy"][0]*canvas["width"],3),
                                  y=round((.22+.60*node["xy"][1])*canvas["height"],3))
        fragment["rotation"]=-node["rotation_deg"]
        fragment["scale"]=dict(x=width/fragment["base_size"][0],y=height/fragment["base_size"][1])
        fragment["arrangement"]={**fragment.get("arrangement",{}),
                                 "layout_origin":"Reused authored build_spatial_graph rule",
                                 "layout_seed":seed}
        if sample_only:
            fragment["arrangement"]["clip_score"]=scores[library_id(fragment)]
    # 图中的自动建议连线不进入文档，作者的显式连接逐字保留。
    document["generation"].update(query=query,seed=seed,rule=rule,inference=inference,
                                   model="OpenCLIP ViT-B-32 / laion2b_s34b_b79k" if sample_only else None,
                                   layout="Authored design rule applied to eligible current-project elements")
    document["generation"]["layout_run"]=dict(
        eligible_fragment_ids=[f["fragment_id"] for f in pool],
        arranged_fragment_ids=[f["fragment_id"] for f in chosen],
        eligible_count=len(pool),arranged_count=count,selection_method=selection_method,
        concept_effect="CLIP ranking" if sample_only else "Study note only",
        other_elements="preserved")
    return validate(document)
