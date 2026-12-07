"""本地 YOLOE 提议、SAM 精细蒙版和按空间层次排布的摄影拼贴。"""
from functools import lru_cache
from hashlib import sha256
import json
import os
from pathlib import Path
import random
from threading import RLock

from PIL import Image, ImageDraw, ImageFilter, ImageOps

HOME = Path.home() / "Downloads"
CACHE = Path(__file__).resolve().parent / "metadata" / "segmentation"
LABELS = ["door", "arch", "staircase", "column", "window", "wall", "building", "chair", "bridge", "railing", "person"]
LOCK = RLock()

def checkpoint(name, default):
    # 只使用现有的本地权重，绝不触发自动下载。
    path = Path(os.environ.get(name, default)).expanduser()
    if not path.is_file():
        raise RuntimeError(f"Local checkpoint missing: {path.name}. Set {name}.")
    return path.resolve()

def sam_path():
    return checkpoint("CSM_SAM", HOME/"sam2.1_b.pt")

@lru_cache(maxsize=1)
def sam_model(path):
    # 整个服务共享模型实例，预测调用由外层锁串行化。
    from ultralytics import SAM
    return SAM(str(path))

@lru_cache(maxsize=1)
def detector(yolo_path, text_path):
    # 显式传入本地 MobileCLIP 权重和文本嵌入，避免库查找远程资源。
    import torch
    from ultralytics import YOLOE
    from ultralytics.nn.text_model import MobileCLIPTS
    model = YOLOE(str(yolo_path))
    encoder = MobileCLIPTS(device=torch.device("cpu"), weight=str(text_path))
    with torch.inference_mode():
        features = encoder.encode_text(encoder.tokenize(LABELS)).detach()
        head = model.model.model[-1]
        embeddings = head.get_tpe(features.reshape(1,len(LABELS),-1))
        model.set_classes(LABELS, embeddings)
    return model

def load_frame(path):
    # 检测、蒙版与预览统一使用同一像素坐标系。
    with Image.open(path) as original:
        source = ImageOps.exif_transpose(original).convert("RGB")
    source.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
    return source

def mask_metrics(mask):
    # 同时衡量源图覆盖率、外接框填充率与源图边缘接触。
    bbox = mask.getbbox()
    if bbox is None:
        return dict(coverage=0.0, fill=0.0, source_edges=0, valid=False)
    x0,y0,x1,y1 = bbox
    width,height = mask.size
    pixels = mask.histogram()[255]
    coverage = pixels/(width*height)
    fill = pixels/((x1-x0)*(y1-y0))
    edges = sum((x0<=1, y0<=1, x1>=width-1, y1>=height-1))
    return dict(coverage=coverage, fill=fill, source_edges=edges,
                valid=0.006<=coverage<=0.55 and fill<0.84 and edges<3)


def usable_mask(candidate, size, point=None):
    # 过滤整图、过小和几乎填满其外接矩形的区域。
    import cv2
    pixels = (candidate > 0.5).astype("uint8")
    # 去除远离主体的小岛，防止零散像素撑大剪影边界。
    components, labels, stats, _ = cv2.connectedComponentsWithStats(pixels, connectivity=8)
    if components < 2:
        return None
    dominant = 1 + int(stats[1:, cv2.CC_STAT_AREA].argmax())
    mask = Image.fromarray((labels == dominant).astype("uint8")*255).resize(size, Image.Resampling.NEAREST)
    bbox = mask.getbbox()
    if bbox is None or (point and not mask.getpixel(tuple(point))):
        return None
    if not mask_metrics(mask)["valid"]:
        return None
    return mask

def sam_mask(source, weight, point=None, box=None):
    # 使用正点或检测矩形提示。SAM 提取轮廓，不提供物体类别。
    params = {"points": [list(point)], "labels": [1]} if point else {"bboxes": [box]}
    result = sam_model(weight).predict(source, device="cpu", imgsz=512, retina_masks=True,
                                       verbose=False, **params)[0]
    if result.masks is not None:
        for candidate in result.masks.data.cpu().numpy():
            mask = usable_mask(candidate, source.size, point)
            if mask is not None:
                return mask
    return None

def extract(row, point=None):
    # 缓存键包含源像素文件、模型版本和提示，缓存不依赖搜索排名。
    path = Path(row["path"])
    weight = sam_path()
    source = load_frame(path)
    if point is not None and not (0 <= point[0] < source.width and 0 <= point[1] < source.height):
        raise ValueError("Select a point inside the source image.")
    detector_warning = ""
    paths = []
    if point is None:
        try:
            paths = [checkpoint("CSM_YOLOE", HOME/"yoloe-26s-seg.pt"),
                     checkpoint("CSM_MOBILECLIP", HOME/"mobileclip2_b.ts")]
        except RuntimeError as error:
            detector_warning = str(error)
    versions = [(str(p),p.stat().st_size,p.stat().st_mtime_ns) for p in [weight,*paths]]
    key = sha256(path.read_bytes()+repr(("v4",versions,LABELS,point)).encode()).hexdigest()
    folder = CACHE/key[:24]
    record = folder/"fragment.json"
    with LOCK:
        if record.is_file():
            return {**json.loads(record.read_text()),"mask":str(folder/"mask.png"),"cutout":str(folder/"cutout.png"), "image_id": row["image_id"], "rank": row["rank"]}
        mask, label, prompt, method = None, "", None, ""
        if paths:
            try:
                prediction = detector(*paths).predict(source, device="cpu", imgsz=640, conf=0.04,
                                                       max_det=24, verbose=False)[0]
                proposals = zip(prediction.boxes.xyxy.tolist(), prediction.boxes.cls.tolist(),
                                prediction.boxes.conf.tolist())
                # 先检查有效建筑框，再考虑人物。排除几乎覆盖整幅画面的框。
                viable = [item for item in proposals if 0.012 <=
                          (item[0][2]-item[0][0])*(item[0][3]-item[0][1])/(source.width*source.height)
                          <= 0.82]
                for box, cls, _ in sorted(viable, key=lambda item: (LABELS[int(item[1])] != "person", item[2]),
                                          reverse=True)[:4]:
                    mask = sam_mask(source, weight, box=box)
                    if mask is not None:
                        label, prompt, method = LABELS[int(cls)], box, "YOLOE box → SAM"
                        break
            except (RuntimeError, ValueError, OSError, ImportError, AttributeError) as error:
                detector_warning = f"Automatic proposal unavailable: {error}"
        if mask is None:
            # 点提示兜底不冒充语义类别；失败时要求使用者选点。
            points = [point] if point else [(source.width//2,source.height*2//3),
                                            (source.width//3,source.height//2)]
            for candidate in points:
                mask = sam_mask(source, weight, point=candidate)
                if mask is not None:
                    label, prompt = "Point-selected fragment", list(candidate)
                    method = "Manual point → SAM" if point else "Unlabelled point → SAM"
                    break
        if mask is None:
            raise ValueError(f"No usable mask for rank {row['rank']}. Click inside an object to refine. {detector_warning}")
        folder.mkdir(parents=True,exist_ok=True)
        mask_path, cutout_path = folder/"mask.png", folder/"cutout.png"
        mask.save(mask_path)
        # 轻微边缘抗锯齿；蒙版外保持透明，裁去无效像素。
        alpha = mask.filter(ImageFilter.GaussianBlur(0.55))
        cutout = source.convert("RGBA")
        cutout.putalpha(alpha)
        cutout.crop(alpha.getbbox()).save(cutout_path)
        data = dict(mask=str(mask_path),cutout=str(cutout_path),label=label,prompt=prompt,
                    method=method,warning=detector_warning,source_size=list(source.size),
                    metrics=mask_metrics(mask))
        pending = folder/"fragment.tmp"
        pending.write_text(json.dumps(data),encoding="utf-8")
        pending.replace(record)
        return {**data,"image_id":row["image_id"],"rank":row["rank"]}

STRUCTURE = {"door", "arch", "staircase", "column", "window", "wall", "building", "bridge", "railing"}


def choose_fragments(selected, ranked, *, top_only=False, include_people=True, target=3):
    # 先用可见前五。仅当未达到目标时，才在距离窗口及其后续排名寻找替补。
    errors, chosen = [], []
    ceiling = ranked[0]["score"]
    used = set()

    def shortlist(rows, replacement=False):
        pool = []
        for row in rows:
            if row["image_id"] in used:
                continue
            used.add(row["image_id"])
            try:
                fragment = extract(row)
            except (RuntimeError, ValueError, OSError, ImportError) as error:
                errors.append(str(error))
                if "Local checkpoint missing" in str(error):
                    break
                continue
            label = fragment["label"]
            if not include_people and label == "person":
                continue
            with Image.open(fragment["cutout"]) as im:
                # 使用缩小的亮度轮廓，结合片名与类别惩罚重复。
                signature = tuple(im.convert("L").resize((6,6)).getdata())
            metrics = fragment["metrics"]
            relevance = max(0, 1-(ceiling-row["score"])/0.16)
            quality = 0.55*(1-metrics["fill"])+0.45*min(metrics["coverage"]/0.08,1)
            useful = 1 if label in STRUCTURE else (0.55 if label=="chair" else 0.4)
            base = 0.53*relevance + 0.24*quality + 0.23*useful
            pool.append({**fragment,"provenance":row,"selection_score":base,"signature":signature})
        while pool and len(chosen)<target:
            def priority(f):
                same_film = any(f["provenance"]["film_title"] and
                                x["provenance"]["film_title"]==f["provenance"]["film_title"] for x in chosen)
                same_type = any(x["label"]==f["label"] for x in chosen)
                similar = max((1-sum(abs(a-b) for a,b in zip(x["signature"],f["signature"]))/(36*255)
                               for x in chosen),default=0)
                return f["selection_score"]-0.09*same_film-0.10*same_type-0.10*similar
            item=max(pool,key=priority)
            pool.remove(item)
            if item["label"]=="person" and any(x["label"]=="person" for x in chosen):
                continue
            item["selection_score"]=priority(item)
            item["selection_reason"]=("Replacement: valid Top 5 layers did not fill the requested composition."
                                      if replacement else "Top 5: selected for relevance, mask quality, utility and diversity.")
            chosen.append(item)

    shortlist(ranked[:5])
    if len(chosen)<target and not top_only and not any("Local checkpoint missing" in err for err in errors):
        start=max(5,selected[0]["rank"]-1)
        # 分批寻找替补，达到目标即停止并保留具体来源。
        # 大距离情况下窗口之后不足时，回看较早的候选。
        for batch in (ranked[start:start+5],ranked[5:start],ranked[start+5:start+15]):
            if len(chosen)>=target:
                break
            shortlist(batch,True)
    for f in chosen:
        f.pop("signature")
    return chosen,errors


def compose(fragments, seed, rule="isolation", *, diagnostics=False):
    # 单一连续地平场景：所有剪影以同一消失点和共用地面为参照。
    rng = random.Random(seed)
    size = (2400,1440)
    canvas = Image.new("RGBA",size,"#dcd3c1")
    draw = ImageDraw.Draw(canvas)
    # 纯绘制的轴测/透视地景不含任何电影像素，留出连续的负空间。
    settings = {
        "isolation": (1160, 715, 270, 630, 1370, 1180),
        "openness": (1240, 740, 575, 580, 1880, 1200),
        "tension": (1250, 730, 175, 930, 1530, 1250),
        "fragmentation": (1300, 690, 345, 670, 1700, 1020),
    }
    vx,horizon,spread,left,right,figure_x = settings.get(rule,settings["isolation"])
    draw.rectangle((0,horizon,2400,1440),fill="#cfc2ac")
    draw.line((0,horizon,2400,horizon),fill="#a89983",width=2)
    deck = [(vx-spread//4,horizon),(vx+spread//4,horizon),
            (vx+spread*2,1440),(vx-spread*2,1440)]
    draw.polygon(deck, fill="#e9dfca", outline="#a99880", width=3)
    for tick in (55,125,220,350,530):
        y=horizon+tick
        span = spread*(0.25+1.75*tick/(1440-horizon))
        draw.line((vx-span,y,vx+span,y),fill="#c1b298",width=2)
    if rule == "isolation":
        # 在主通道设置一道不相接的短缝，将前景人物与远处门洞分开。
        draw.polygon([(951, 921), (1369, 921), (1379, 936), (941, 936)], fill="#c6b79f")
    # 同一平面上的参考线与基座将建筑及人物连成有尺度的空间。
    for edge in (200,490,1940,2240):
        draw.line((vx,horizon,edge,1440),fill="#b8a990",width=2)
    structures = [f for f in fragments if f["label"]!="person"]
    figures = [f for f in fragments if f["label"]=="person"]
    layers = []
    # 优先把宽构件作为中景门廊，把垂直构件作为近处空间边界。
    def aspect(fragment):
        with Image.open(fragment["cutout"]) as im:
            return im.width/im.height
    structures.sort(key=aspect,reverse=True)
    placements = [(right, 940, 920, 690), (left, 1205, 660, 900), (1560, 1220, 560, 560)]
    planned = list(zip(structures,placements)) + [(f,(figure_x+i*130,1245-i*85,155,262)) for i,f in enumerate(figures)]
    for i,(frag,(x,y,w,h)) in enumerate(planned):
        with Image.open(frag["cutout"]) as image:
            piece = ImageOps.contain(image.convert("RGBA"),(w,h),Image.Resampling.LANCZOS)
        turn = rng.uniform(-1.2,1.2) + ((-8,10,-5)[i%3] if rule=="fragmentation" else 0)
        piece = piece.rotate(turn,Image.Resampling.BICUBIC,expand=True)
        x += rng.randint(-15,15)
        layer = Image.new("RGBA",size)
        layer.alpha_composite(piece,(x-piece.width//2,y-piece.height))
        # 地面投影补充遮挡关系，轮廓外没有电影背景。
        shade = Image.new("RGBA",size)
        footprint = max(34,min(piece.width//2, 290))
        ImageDraw.Draw(shade).ellipse((x-footprint,y-19,x+footprint,y+26), fill=(52,43,36,53))
        canvas.alpha_composite(shade.filter(ImageFilter.GaussianBlur(16)))
        canvas.alpha_composite(layer)
        if diagnostics:
            layers.append((frag,layer))
    return (canvas,layers) if diagnostics else canvas


def compose_graph(graph, fragments, *, layer_style=None):
    # 使用中间图的深度、比例和相邻关系构图，留白替代固定透视网格。
    size=(2400,1440)
    canvas=Image.new("RGBA",size,"#dcd3c1")
    draw=ImageDraw.Draw(canvas)
    from math import hypot
    by_id={f["image_id"]:f for f in fragments}
    coordinates={n["fragment_id"]:(round(n["xy"][0]*2400),round(610+n["xy"][1]*750))
                 for n in graph["nodes"]}
    # 只有实际邻接关系才画连接线；发光、固定地平线和大型地景均省去。
    for edge in graph["edges"]:
        ax,ay=coordinates[edge["from"]]
        bx,by=coordinates[edge["to"]]
        dx,dy=bx-ax,by-ay
        length=hypot(dx,dy) or 1
        half=edge["width"]*115
        ox,oy=-dy/length*half,dx/length*half
        sections=((0,.46),(.54,1)) if edge["interrupted"] else ((0,1),)
        for start,end in sections:
            x0,y0,x1,y1=ax+start*dx,ay+start*dy,ax+end*dx,ay+end*dy
            draw.polygon([(x0+ox,y0+oy),(x1+ox,y1+oy),(x1-ox,y1-oy),(x0-ox,y0-oy)],
                         fill="#cbc0aa",outline="#b0a38b")
    layers=[]
    for node in graph["nodes"]:
        fragment=by_id[node["image_id"]]
        w,h=(max(1,round(f*p)) for f,p in zip(node["scale"],size))
        with Image.open(fragment["cutout"]) as source:
            original_size=source.size
            piece=source.convert("RGBA").resize((w,h),Image.Resampling.LANCZOS)
        piece=piece.rotate(node["rotation_deg"],Image.Resampling.BICUBIC,expand=True)
        # 可选绘制样式不修改构件几何、蒙版或常规合成。
        if layer_style is not None:
            piece=layer_style(piece)
        x,y=coordinates[node["fragment_id"]]
        position=(x-piece.width//2,y-piece.height)
        layer=Image.new("RGBA",size)
        layer.alpha_composite(piece,position)
        canvas.alpha_composite(layer)
        # 写入真实投影参数与图层像素范围，供检查器及导出核查。
        transform={"position_px":list(position),"scale_xy":[w/original_size[0],h/original_size[1]],
                   "rotation_deg":node["rotation_deg"],"alpha_bbox":list(layer.getbbox())}
        layers.append(({**fragment,"fragment_id":node["fragment_id"],"transform":transform},layer))
    return canvas,layers


def diagnostic_sheet(rows, composite, layers, rejected=()):
    # 五列保留每一步；被拒绝的旧蒙版也显示数值与无效标记。
    from PIL import ImageFont
    font = ImageFont.load_default(size=16)
    width, height = 1700, 100+220*(len(layers)+len(rejected))
    sheet = Image.new("RGB",(width,height),"#272421")
    draw = ImageDraw.Draw(sheet)
    for j,title in enumerate(("01  Original film frame","02  SAM mask","03  Alpha cutout",
                              "04  Transformed layer","05  Final composition")):
        draw.text((j*340+12,23),title,font=font,fill="#f3e5d0")
    source_by_id = {row["image_id"]:row for row in rows}
    entries = [(f,layer,True) for f,layer in layers]+[(f,None,False) for f in rejected]
    for i,(fragment,layer,accepted) in enumerate(entries):
        y = 57+i*220
        row = source_by_id[fragment["image_id"]]
        with Image.open(fragment["mask"]) as mask, Image.open(fragment["cutout"]) as cutout:
            m = mask_metrics(mask)
            values = [load_frame(row["path"]),mask,cutout,layer,composite if accepted else None]
            for j,im in enumerate(values):
                if im is None:
                    continue
                thumbnail = ImageOps.contain(im.convert("RGBA"),(316,165))
                xy=(j*340+(340-thumbnail.width)//2,y)
                sheet.paste(thumbnail,xy,thumbnail)
        text = (f"#{fragment['rank']}  {row['image_id']}  ·  {fragment['label']}  ·  "
                f"source coverage {m['coverage']:.1%}  ·  box fill {m['fill']:.1%}  ·  "
                f"source edges {m['source_edges']}  ·  {'PASS' if accepted else 'INVALID'}")
        draw.text((14,y+174),text,font=font,fill="#e5d4b6" if accepted else "#ff907c")
    return sheet
