"""本地电影场景检索、拼贴与三维空间生成。"""
import argparse
import base64
from io import BytesIO
import csv
import hashlib
import json
import os
from pathlib import Path
import random
import tempfile

import gradio as gr
import open_clip
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps
import torch
from torch.nn.functional import normalize

from architectural_translation import distance_parameters, export_obj, geometry, preview
from pixel_mode import BLOCK_SIZES, pixel_preview, bind_comparison
from object_montage import choose_fragments, compose_graph, diagnostic_sheet, extract, load_frame
from spatial_representation import build_spatial_graph, graph_geometry
from human_review import JUDGMENTS, append_judgment
from blender_link import send_to_blender

ROOT = Path(__file__).resolve().parent
MODEL = "ViT-B-32"
TAG = "laion2b_s34b_b79k"
PACKAGE_ROOT = ROOT.parent
# 有组织的副本直接使用自身数据目录。
DEFAULT_FILM_DIR = PACKAGE_ROOT/"02_Datasets/Cinematic_Frames"
EXPORT_ROOT = PACKAGE_ROOT/"05_Exports/Generated"
EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

def csv_rows(path):
    if not path.is_file():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def inventory(directory, dataset):
    # 打包清单保留原始文件名用于显示，使用无冲突的本地副本作输入。
    if dataset == "cinema" and directory == DEFAULT_FILM_DIR.resolve():
        records = csv_rows(directory/"runtime_inventory.csv")
        return [{**r, "path":str(directory/r["path"]), "creator":"", "license_url":"",
                 "attribution":"", "verified_on":""} for r in records]
    # 优先保留原始档案的 ID 与来源信息，并跳过无法解码的图片。
    # 支持两个既有档案的元数据文件名，同时保留同目录覆盖机制。
    metadata = {r.get("filename"): r for file in (
        directory.parent / "film_stills_metadata.csv", directory.parent / "metadata.csv",
        directory / "metadata.csv") for r in csv_rows(file)}
    rows = []
    for path in sorted(directory.glob("*")):
        if path.suffix.lower() not in EXTENSIONS or not path.is_file():
            continue
        try:
            with Image.open(path) as img:
                img.verify()
            with Image.open(path) as img:
                img.load()
        except (OSError, ValueError):
            print(f"跳过无法读取的图片：{path}", flush=True)
            continue
        original = metadata.get(path.name, {})
        image_id = original.get("image_id") or path.name
        rows.append(dict(image_id=f"{dataset}:{image_id}", dataset=dataset, filename=path.name,
                         path=str(path), film_title=original.get("film_title", ""),
                         source=original.get("source_page") or original.get("source_url", ""),
                         source_url=original.get("source_url", ""),
                         usage=original.get("license_or_usage_notes", ""),
                         spatial_category=original.get("spatial_category", ""),
                         creator=original.get("creator", ""), license_url=original.get("license_url", ""),
                         attribution=original.get("attribution", ""), verified_on=original.get("verified_on", "")))
    return rows

def curated_additions(original):
    # 清单只引用本机原件。保留文件名，使用来源池前缀区分同名图片。
    pools = {
        "simple": Path.home() / "Downloads/film_stills_simple_dataset/images",
        "filmgrab": Path.home() / "Downloads/filmgrab_cinematic_frames_dataset/images",
    }
    selection = csv_rows(ROOT / "archive_expansion/selection.csv")
    known = {hashlib.sha256(Path(row["path"]).read_bytes()).digest() for row in original}
    result = []
    for pool, directory in pools.items():
        selected = {row["filename"]: row["spatial_category"] for row in selection if row["pool"] == pool}
        for row in inventory(directory, "cinema"):
            if row["filename"] not in selected or not row["source"] or not row["usage"]:
                continue
            digest = hashlib.sha256(Path(row["path"]).read_bytes()).digest()
            if digest in known:
                continue
            known.add(digest)
            row["image_id"] = f"cinema:{pool}:{row['image_id'].split(':', 1)[1]}"
            row["spatial_category"] = selected[row["filename"]]
            result.append(row)
    return result


class Archive:
    def __init__(self, film_dir, reference_dir, checkpoint, expand=False):
        films = inventory(film_dir, "cinema")
        # 自定义电影目录仍可独立运行；默认启动才合并策展清单。
        if expand and film_dir != DEFAULT_FILM_DIR.resolve():
            films += curated_additions(films)
        self.rows = films + inventory(reference_dir, "reference")
        if sum(r["dataset"] == "cinema" for r in self.rows) < 3:
            raise SystemExit(f"至少需要三张可读取的电影图片。请检查 {film_dir}")
        self.words = csv_rows(ROOT / "spatial_vocabulary.csv")
        self.device = os.environ.get("CSM_DEVICE", "mps" if torch.backends.mps.is_available() else "cpu")
        # 沿用安全版 Notebook 的架构、权重和预处理，直接读取已缓存的权重。
        self.model, _, self.preprocess = open_clip.create_model_and_transforms(
            MODEL, pretrained=str(checkpoint) if checkpoint else TAG)
        self.model.to(self.device).eval()
        self.tokenizer = open_clip.get_tokenizer(MODEL)
        self.image_vectors = self.load_image_vectors(checkpoint)
        self.word_vectors = self.encode_text([word["concept"] for word in self.words])
        self.image_concepts = self.image_vectors @ self.word_vectors.T

    @torch.inference_mode()
    def encode_text(self, queries):
        tokens = self.tokenizer(queries).to(self.device)
        return normalize(self.model.encode_text(tokens).float(), dim=-1).cpu()

    @torch.inference_mode()
    def load_image_vectors(self, checkpoint):
        # 电影继续复用旧缓存；参考图单独缓存，增删参考图无需重算电影嵌入。
        films = [row for row in self.rows if row["dataset"] == "cinema"]
        references = [row for row in self.rows if row["dataset"] == "reference"]
        film_vectors = self.cache_vectors(films, checkpoint, "embeddings")
        if not references:
            return film_vectors
        return torch.cat((film_vectors, self.cache_vectors(references, checkpoint, "reference-embeddings")))

    @torch.inference_mode()
    def cache_vectors(self, rows, checkpoint, prefix):
        # 用图像内容和模型权重标识缓存；替换图片后会重新计算。
        digest = hashlib.sha256(f"{MODEL}:{TAG}:{open_clip.__version__}".encode())
        if checkpoint:
            digest.update(str(checkpoint.resolve()).encode())
            digest.update(str(checkpoint.stat().st_mtime_ns).encode())
        for row in rows:
            digest.update(hashlib.sha256(Path(row["path"]).read_bytes()).digest())
        # 试点参考图可以使用独立缓存；电影仍复用原有缓存。
        folder = (getattr(self,"reference_cache_dir",ROOT/"metadata")
                  if prefix=="reference-embeddings" else ROOT/"metadata")
        folder.mkdir(exist_ok=True)
        target = folder / f"{prefix}-{digest.hexdigest()[:20]}.pt"
        if target.exists():
            print(f"读取缓存：{target.name}", flush=True)
            return torch.load(target, map_location="cpu", weights_only=True)
        print(f"编码 {len(rows)} 张图像，设备 {self.device}", flush=True)
        vectors = []
        for i in range(0, len(rows), 8):
            batch = []
            for row in rows[i:i+8]:
                with Image.open(row["path"]) as img:
                    batch.append(self.preprocess(ImageOps.exif_transpose(img).convert("RGB")))
            vectors.append(normalize(self.model.encode_image(torch.stack(batch).to(self.device)).float(), dim=-1).cpu())
        result = torch.cat(vectors)
        with tempfile.NamedTemporaryFile(dir=folder, suffix=".pt", delete=False) as tmp:
            temp_path = Path(tmp.name)
        try:
            torch.save(result, temp_path)
            temp_path.replace(target)
        finally:
            temp_path.unlink(missing_ok=True)
        return result

    def rank(self, query):
        # 两个张力词使用同一个文本嵌入和确切的设计规则。
        if query.strip().casefold() in {"tension", "spatial tension"}:
            query = "spatial tension"
        vector = self.encode_text([query])[0]
        word_index = next((i for i,w in enumerate(self.words) if w["concept"] == query.casefold()),
                          int((self.word_vectors @ vector).argmax()))
        ranked = {"cinema": [], "reference": []}
        for i, score in sorted(enumerate((self.image_vectors @ vector).tolist()), key=lambda pair: -pair[1]):
            record = self.rows[i]
            group = ranked[record["dataset"]]
            concept_index = int(self.image_concepts[i].argmax())
            group.append({**record, **self.words[concept_index], "score": score, "rank": len(group)+1,
                          "concept_score": float(self.image_concepts[i, concept_index])})
        return self.words[word_index], ranked

def generate_collage(rows, seed):
    # 沿用 Notebook 的随机裁切、等比缩放和叠放；增加斜切蒙版与来源编号。
    rng = random.Random(seed)
    canvas = Image.new("RGB", (1200, 740), "#201e1b")
    positions = [(24,24,785,487),(560,91,615,453),(285,330,849,338)]
    draw = ImageDraw.Draw(canvas)
    for row, (x,y,w,h) in zip(rows, positions):
        with Image.open(row["path"]) as img:
            img = ImageOps.exif_transpose(img).convert("RGB")
            cw, ch = max(1,int(img.width*rng.uniform(.67,.95))), max(1,int(img.height*rng.uniform(.67,.95)))
            left, top = rng.randint(0,img.width-cw), rng.randint(0,img.height-ch)
            fragment = ImageOps.fit(img.crop((left,top,left+cw,top+ch)), (w,h))
            fragment = ImageEnhance.Contrast(fragment).enhance(1.10)
        mask = Image.new("L", (w,h))
        ImageDraw.Draw(mask).polygon([(0,0),(w-1,0),(w-1,h-1),(40,h-1),(0,h-42)], fill=235)
        canvas.paste(fragment, (x,y), mask)
        tag = f"{row['rank']:02d}  {row['filename']}"
        draw.rectangle((x+10,y+10,x+220,y+35), fill="#201e1b")
        draw.text((x+17,y+16), tag[:29], fill="#f3e8d2", font=ImageFont.load_default())
    # 更新导出图上的项目署名；保留原有排版与构图。
    draw.text((25,705), "FRAGMENTS OF CINEMA   /   SOURCE RANKS SHOWN ABOVE",
              fill="#e1d3b7", font=ImageFont.load_default())
    return canvas

RECTANGULAR = "Original rectangular collage"
SILHOUETTES = "Segmentation-based collage"


def apply_silhouettes(data, output_dir, fragments, rows, rejected=()):
    # 记录真实使用的来源、替补与构图参数，避免将剪影来源和几何来源混淆。
    by_id = {r["image_id"]:r for r in rows}
    fragments = [{**f, "provenance":by_id[f["image_id"]]} for f in fragments]
    chosen = {f["image_id"] for f in fragments}
    requested = {r["image_id"] for r in data["selected"]}
    substitutions = {"unused_selected":sorted(requested-chosen), "added_ranked":sorted(chosen-requested)}
    rule = data["query_concept"]["rule"]
    signature = hashlib.sha256(json.dumps(["source-scene-v2",rule,data["seed"],data["semantic_distance"],fragments],sort_keys=True).encode()).hexdigest()[:12]
    png = output_dir / f"silhouette-{signature}.png"
    metadata = output_dir / f"composition-{signature}.json"
    debug = output_dir / f"diagnostics-{signature}.png"
    # 中间图先驱动二维构图，并在导出中保留可复算的数据。
    graph = build_spatial_graph(fragments,data["seed"],rule,data["semantic_distance"])
    scene, layers = compose_graph(graph,fragments)
    scene.save(png)
    diagnostic_sheet(rows,scene,layers,rejected).save(debug)
    # 保存每张实际透视图层，检查器直接显示该图层。
    fragments = []
    for order,(fragment,layer) in enumerate(layers,1):
        layer_path = output_dir / f"layer-{signature}-{order:02d}.png"
        layer.save(layer_path)
        fragments.append({**fragment,"layer":str(layer_path),"layer_order":order})
    # 同一中间图输出三维代理体块；原有零距离基准模型保留。
    rooms,boxes = graph_geometry(graph)
    model_dir = output_dir / f"model-{signature}"
    model_dir.mkdir(exist_ok=True)
    axonometric, obj = model_dir/"axonometric.png", model_dir/"architecture.obj"
    preview(boxes).save(axonometric)
    export_obj(boxes,obj)
    data = {**data, "rooms":rooms, "boxes":boxes, "montage_mode":SILHOUETTES, "fragments":fragments, "substitutions":substitutions,
            "montage_diagnostics":str(debug), "spatial_graph":graph}
    metadata.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(png),str(metadata),str(debug),str(axonometric),str(obj)


def segment_selected(files, selected, ranked, rejected=(), *, top_only=False, include_people=True, target=5):
    # 严格模式至少需要两件剪影；禁止把原始矩形画面悄悄顶替回去。
    fragments, errors = choose_fragments(selected,ranked,top_only=top_only,include_people=include_people,target=target)
    by_id = {r["image_id"]:r for r in ranked}
    rows = list({r["image_id"]:r for r in [*ranked[:5], *([] if top_only else selected),
                 *(by_id[f["image_id"]] for f in fragments)]}.values())
    debug = None
    if len(fragments)>=2:
        path = Path(files[3])
        data = json.loads(path.read_text(encoding="utf-8"))
        files[0],files[3],debug,files[1],files[2] = apply_silhouettes(data,path.parent,fragments,rows,rejected)
    else:
        files[0] = None
    return fragments,errors,rows,debug


def render(query, distance, seed, ranking, output_dir):
    word, ranked = ranking
    films = ranked["cinema"]
    distance, seed = int(distance), int(seed)
    # 在排序列表中移动三图窗口；距离是归一化的排名位置。
    start = (len(films)-3) * distance // 100
    selected = films[start:start+3]
    rooms, boxes = geometry(word["rule"], selected, distance)
    baseline_rooms, baseline_boxes = geometry(word["rule"], films[:3])
    # 固定当前查询的零距离模型做对照；两侧使用同一套转译规则。
    output_dir.mkdir(parents=True, exist_ok=True)
    collage_path = output_dir / "collage.png"
    preview_path = output_dir / "axonometric.png"
    obj_path = output_dir / "architecture.obj"
    json_path = output_dir / "composition.json"
    csv_path = output_dir / "ranked_results.csv"
    generate_collage(selected, seed).save(collage_path)
    preview(boxes).save(preview_path)
    preview(baseline_boxes).save(output_dir / "baseline.png")
    export_obj(boxes, obj_path)
    json_path.write_text(json.dumps(dict(query=query, semantic_distance=distance, seed=seed,
                                        model=f"{MODEL}/{TAG}", query_concept=word,
                                        selected=selected, rooms=rooms, boxes=boxes,
                                        distance_parameters=distance_parameters(distance),
                                        baseline=dict(selected=films[:3], rooms=baseline_rooms, boxes=baseline_boxes)),
                                    ensure_ascii=False, indent=2), encoding="utf-8")
    chosen = {r["image_id"] for r in selected}
    records = [{**row, "selected": row["image_id"] in chosen}
               for rows in ranked.values() for row in rows]
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    return [str(p) for p in (collage_path, preview_path, obj_path, json_path, csv_path)], selected

def exhibition_header(rows):
    # 从现有电影档案选取封面，压缩后内嵌，避免公开整个源图目录。
    films = [row for row in rows if row["dataset"] == "cinema"]
    cover = next((row for row in films if row["filename"] == "frame_0002.jpg"), films[0])
    with Image.open(cover["path"]) as source:
        frame = ImageOps.exif_transpose(source).convert("RGB")
        frame.thumbnail((1200, 720))
        buffer = BytesIO()
        frame.save(buffer, format="JPEG", quality=85)
    src = base64.b64encode(buffer.getvalue()).decode("ascii")
    # 封面继续使用原档案画面，只替换对外项目名称与导语。
    return f"""
    <header class="exhibition-hero">
      <img src="data:image/jpeg;base64,{src}" alt="" class="hero-frame">
      <div class="hero-copy">
        <p class="folio">UCL Bartlett <span></span> DfPI / RC11</p>
        <h1>Fragments <em>of Cinema</em></h1>
        <p class="project-subtitle">Reconstructing Architecture Through Machine Interpretation</p>
        <p class="research-question">Search film stills by spatial concept, then trace how the results become a photomontage and a new architectural composition.</p>
      </div>
      <nav class="hero-nav" aria-label="Exhibition sections">
        <a href="#image-archive">Archive</a>
        <a href="#architecture">Architecture</a>
        <a href="#methodology">Methodology</a>
      </nav>
    </header>
    """


def build_app(archive, pilot=None, element_index=None):
    def search(query):
        query = query.strip()
        if not query:
            raise gr.Error("Enter an architectural concept.")
        return query, archive.rank(query)

    def update(query, distance, seed, state, mode=SILHOUETTES, top_only=False, include_people=True, target=5, strategy="Auto"):
        query = query.strip()
        if not state or query != state[0]:
            state = search(query)
        word, ranked = state[1]
        destination = Path(tempfile.mkdtemp(prefix="study-", dir=generated))
        files, selected = render(query, distance, seed, state[1], destination)
        # 复杂度限制只作用于剪影，不改变原始排名与矩形模式。
        target = int(target)
        # 先保存语义结果与原始几何基准，再在显式启用时分流构件搜索。
        semantic_ranked = ranked["cinema"]
        element_rows, element_target, element_notice = [], None, ""
        if element_index is not None:
            from element_retrieval.engine import ELEMENT, query_target
            element_target = query_target(query,strategy)
            if strategy == ELEMENT and not element_target:
                element_notice = "No supported target in this query. Try staircase, doorway, corridor, column, arch, window or wall."
        if element_target:
            element_rows = element_index.rank(element_target,semantic_ranked)
            fragments = element_index.select(element_rows,top_only,target)
            montage_rows = [r for r in element_rows if not top_only or r["element_rank"]<=5]
            debug,errors = None,[]
            source = Path(files[3])
            data = json.loads(source.read_text())
            data["element_retrieval"] = dict(target=element_target,strategy=strategy,
                                            ranks=[dict(image_id=r["image_id"],clip_rank=r["rank"],
                                                        element_rank=r["element_rank"],status=r["status"],
                                                        reason=r["reason"]) for r in element_rows])
            # 构件模式允许单一已核实轮廓，且绝不以无关照片填充。
            if fragments:
                files[0],files[3],debug,files[1],files[2] = apply_silhouettes(data,destination,fragments,montage_rows)
            else:
                source.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
                files[0] = None
            element_notice = (f"**Target: {element_target}** · {len(fragments)} verified target mask(s). "
                              + ("Element ranks " + ", ".join(f"#{f['element_rank']}" for f in fragments)
                                 + " · semantic ranks " + ", ".join(f"#{f['rank']}" for f in fragments) + "."
                                 if fragments else "No verified target mask is available. Confirm a frame and click the target to refine it."))
        elif element_notice:
            files[0] = None
            fragments,errors,montage_rows,debug = [],[],selected,None
        else:
            fragments,errors,montage_rows,debug = (segment_selected(files, selected, semantic_ranked, top_only=top_only, include_people=include_people,target=target)
                                                   if mode == SILHOUETTES else ([], [], selected, None))
        displayed = element_rows or semantic_ranked
        segment_state = dict(files=files, rows=montage_rows, fragments=fragments, debug=debug,target=target,
                             include_people=include_people,element_target=element_target)
        used = {f["image_id"] for f in fragments}
        frame_choices = [(f"#{r.get('element_rank',r['rank']):02d} · {r['film_title'] or r['filename']}"
                          + (" · used in montage" if r["image_id"] in used else ""), r["image_id"])
                         for r in montage_rows]
        current_id = next(iter(fragments), {}).get("image_id") or (frame_choices[0][1] if mode == SILHOUETTES or element_target else None)
        original_frame, mask_frame, cutout_frame, layer_frame, fragment_summary, fragment_note = fragment_preview(current_id, segment_state)
        segment_note = element_notice or (segmentation_status(fragments, errors, target) if mode == SILHOUETTES else "")

        def gallery(rows):
            # 传递缩略图给 Gradio，源图目录仍只由应用读取。
            items = []
            for row in rows:
                with Image.open(row["path"]) as img:
                    thumb = ImageOps.exif_transpose(img).convert("RGB")
                    thumb.thumbnail((760, 500))
                # 同名档案帧可通过已有片名区分。
                identifier = f"{row['film_title']} · {row['filename']}" if row["film_title"] else row["filename"]
                caption=f"#{row['rank']:02d} · {row['score']:.3f}"
                if "element_rank" in row:
                    caption=(f"Element #{row['element_rank']} · {row['status']} · "
                             f"CLIP #{row['rank']} / {row['score']:.3f}")
                items.append((thumb,f"{caption}\n{identifier}"))
            return items

        table = [[row[k] for k in ("dataset","rank","filename","score","concept","film_title","source")]
                 for rows in ranked.values() for row in rows]
        ranks = ", ".join(f"#{row['rank']}" for row in selected)
        # 与实际导出的共享图保持一致；构件研究允许单个轮廓。
        graph_ranks = ", ".join(f"#{f['rank']}" for f in fragments)
        status = f"**{word['rule'].title()}** · {word['concept']}  \n"
        status += (f"Shared montage / model ranks {graph_ranks}" if len(fragments)>=2 or (element_target and fragments)
                   else f"Original geometry ranks {ranks}")
        # 审阅范围包括当前显示的结果以及偏移后进入拼贴的帧。
        review_rows = {r["image_id"]: r for r in displayed[:6]+selected+ranked["reference"][:6]}
        choices = [(f"{r['dataset']} #{r['rank']} · {r['film_title'] or r['filename']} · {r['score']:.3f}", key)
                   for key, r in review_rows.items()]
        parameters = json.loads(Path(files[3]).read_text(encoding="utf-8"))
        comparison = comparison_message(parameters, ranked["cinema"][:3])
        output = (state, gallery(displayed[:6]), gallery(selected), gallery(ranked["reference"][:6]),
                table, status, files[0], files[1], [f for f in files if f], files[3], "",
                str(destination / "baseline.png"), files[1], comparison,
                gr.update(choices=choices, value=None), gr.update(value=None,visible=False), None, "",
                gr.update(visible=True),
                segment_state, gr.update(visible=mode == SILHOUETTES or bool(element_target)),
                gr.update(choices=frame_choices, value=current_id),
                original_frame, mask_frame, cutout_frame, layer_frame, fragment_summary, fragment_note, segment_note, segment_note,
                fragment_files(fragments, debug))

        if element_index is None:
            return output
        element_table=[]
        for r in element_rows:
            reason=("Included: reviewed target silhouette" if r["image_id"] in used else
                    "Reviewed target mask outside the current layer / rank limit" if r["mask_reviewed"] else
                    "No reviewed target mask; excluded from montage")
            element_table.append([r["element_rank"],r["rank"],r["film_title"] or r["filename"],
                                  round(r["score"],4),r["status"],r["detected_category"] or "—",
                                  round(r["detector_confidence"],3), r["reason"],reason])
        semantic_table=[[r["rank"],r["film_title"] or r["filename"],round(r["score"],4)]
                        for r in semantic_ranked[:10]]
        choices=[(f"#{r['element_rank']} · {r['film_title'] or r['filename']} · {r['status']}",r["image_id"])
                 for r in element_rows]
        return (*output, gr.update(visible=bool(element_target)), semantic_table,element_table,
                gr.update(choices=choices,value=None),dict(target=element_target,rows=element_rows),None,"","")

    def comparison_message(parameters, baseline):
        # 区分固定的旧版检索基准与共享图驱动的新建筑。
        distance = parameters["semantic_distance"]
        original = "; ".join(f"#{r['rank']} · {r['concept']} ({r['score']:.3f})" for r in baseline)
        graph = parameters.get("spatial_graph")
        if graph:
            ranks = ", ".join(f"#{n['rank']}" for n in graph["nodes"])
            details = (f"Current model: {len(graph['nodes'])} authored spatial proxies from montage ranks {ranks}. "
                       f"The same graph places the cutouts and creates {len(graph['edges'])} 3D relationships. "
                       "The baseline uses the original three-room rule model.")
        else:
            shift = distance_parameters(distance)
            details = (f"Authored shift factors: spacing ×{shift['spacing_scale']:.2f}, "
                       f"openings ×{shift['opening_scale']:.2f}, wall height ×{shift['height_scale']:.2f}.")
        return f"**CLIP baseline:** {original}  \nDistance **{distance} / 100** · {details}"

    def segmentation_status(fragments, errors=(), target=5):
        count = len(fragments)
        status = (f"**{count} SAM silhouettes** · 2400 × 1440 PNG. "
                  + "Used CLIP ranks: " + ", ".join(f"#{f['rank']}" for f in fragments) + ". "
                  + ("Replacements outside Top 5: " + ", ".join(f"#{f['rank']}" for f in fragments if f["rank"]>5) + "."
                     if any(f["rank"]>5 for f in fragments) else "All layers are from the Top 5.")
                  if count >= 2 else
                  "Fewer than two usable silhouettes. Select a source and click an object to refine the mask.")
        if count < target:
            status += f" Requested {target}; only {count} eligible fragment(s) in the allowed sources."
        return status + ("  \n" + "  \n".join(errors[:3]) if errors else "")

    def fragment_files(fragments, debug=None):
        # 同一下载区提供剪影、蒙版和五阶段诊断图。
        assets = [file for frag in fragments for file in (frag["mask"], frag["cutout"])]
        return assets + ([debug] if debug else [])

    def fragment_preview(image_id, state):
        # 摘要仅展示识别与来源身份，数值与原始链接放在折叠的技术区。
        if not image_id or not state:
            return None, None, None, None, "", ""
        source = next((r for r in state["rows"] if r["image_id"] == image_id), None)
        if source is None:
            return None, None, None, None, "", ""
        frag = next((r for r in state["fragments"] if r["image_id"] == image_id), None)
        original = load_frame(source["path"])
        title = source["film_title"] or "Film title not recorded"
        membership = "Top 5 source" if source["rank"] <= 5 else "Outside Top 5"
        summary = f"**{title}**  \nCLIP rank **#{source['rank']}** · {membership}"
        details = [
            f"**CLIP similarity:** {source['score']:.4f}",
            f"**Source filename:** {source['filename']}",
        ]
        if source["source"]:
            details.append(f"**Source:** {source['source']}")
        if frag is None:
            return (original, None, None, None, summary + " · No final layer",
                    "  \n".join(details))
        metrics = frag["metrics"]
        summary += f" · **{frag['label']}**"
        details.extend([
            f"**Method:** {frag['method']}",
            f"**Mask coverage:** {metrics['coverage']:.1%}",
            f"**Bounding-box fill:** {metrics['fill']:.1%}",
            f"**Selection rationale:** {frag.get('selection_reason','Manual point selection.')}",
        ])
        if frag["warning"]:
            details.append(frag["warning"])
        data=json.loads(Path(state["files"][3]).read_text())
        saved=next((item for item in data.get("fragments",[]) if item["image_id"]==image_id),{})
        if saved:
            pose = saved["transform"]
            scale = ", ".join(f"{value:.2f}" for value in pose["scale_xy"])
            summary += f" · Layer {saved['layer_order']}"
            details.append(f"**Transform:** origin {pose['position_px']} px · scale {scale} · "
                           f"rotation {pose['rotation_deg']:.1f}°")
        return original, frag["mask"], frag["cutout"], saved.get("layer"), summary, "  \n".join(details)

    def refine_fragment(image_id, state, evt: gr.SelectData):
        # Gradio 图片事件使用原图坐标；错选时保留之前的版本。
        if not state or not image_id or not isinstance(evt.index, (list, tuple)):
            raise gr.Error("Select a source frame and click inside an object.")
        row = next((r for r in state["rows"] if r["image_id"] == image_id), None)
        if row is None:
            raise gr.Error("This frame is no longer in the current selection.")
        target_element = state.get("element_target")
        try:
            if target_element:
                from element_retrieval.engine import target_cutout
                decision=element_index.decisions().get((target_element,image_id),{})
                if decision.get("choice")!="Present":
                    raise ValueError("Save a Present confirmation in Element verification before choosing a target point.")
                coords=tuple(map(int,evt.index))
                fragment=target_cutout(row,target_element,point=coords,manual=True)
                if fragment is None:
                    raise ValueError("SAM could not isolate a usable target region at this point.")
                element_index.confirm(target_element,image_id,"Present",point=list(coords))
                fragment["element_rank"]=row["element_rank"]
                fragment["element_verification"]="User"
            else:
                fragment = extract(row, point=tuple(map(int, evt.index)))
        except (RuntimeError, ValueError, OSError, ImportError) as error:
            raise gr.Error(str(error)) from error
        # 优先保留其他已选轮廓；第四件人工剪影替换排序末尾的一件。
        others = [f for f in state["fragments"] if f["image_id"]!=image_id]
        fragment["selection_reason"] = "Manually refined with a SAM point."
        target = state["target"]
        fragments = [fragment,*others[:target-1]]
        files = list(state["files"])
        path = Path(files[3])
        data = json.loads(path.read_text(encoding="utf-8"))
        debug = None
        if len(fragments)>=2 or target_element:
            files[0],files[3],debug,files[1],files[2] = apply_silhouettes(data,path.parent,fragments,state["rows"])
        state = {**state, "files":files, "fragments":fragments, "debug":debug}
        _, mask, cutout, layer, summary, note = fragment_preview(image_id,state)
        current=json.loads(Path(files[3]).read_text())
        model_note=("Shared montage / model ranks " + ", ".join(f"#{f['rank']}" for f in fragments)
                    if current.get("spatial_graph") else "Original three-room geometry")
        notice=(f"**Target: {target_element}** · element ranks "
                + ", ".join(f"#{f['element_rank']}" for f in fragments)
                if target_element else segmentation_status(fragments,target=target))
        return (state, files[0], [f for f in files if f], files[3], files[1], files[1],
                comparison_message(current,current["baseline"]["selected"]),model_note, mask, cutout, layer, summary, note,
                notice, notice, fragment_files(fragments,debug))


    def current_review(image_id, state):
        # 根据已完成检索的会话状态匹配图片，避免把旧结果记到新查询下。
        if state and image_id:
            return next((r for rows in state[1][1].values() for r in rows
                         if r["image_id"] == image_id), None)
        return None

    def show_review(image_id, state):
        # 空选择与读取失败分开显示；返回像素，让 Gradio 使用自身文件缓存。
        hidden = gr.update(value=None,visible=False)
        if not image_id:
            return hidden, None, "", gr.update(visible=True)
        record = current_review(image_id,state)
        if record is None:
            return hidden, None, "Preview unavailable. Run the query and select a current result.", gr.update(visible=False)
        try:
            with Image.open(Path(record["path"]).resolve(strict=True)) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
                image.thumbnail((840,560))
        except (OSError,ValueError) as error:
            return hidden, None, f"Preview unavailable for {record['filename']}: {error}", gr.update(visible=False)
        return gr.update(value=image,visible=True), None, "", gr.update(visible=False)

    def save_review(query, image_id, value, state):
        record = current_review(image_id, state)
        if record is None or value not in JUDGMENTS or query.strip() != state[0]:
            raise gr.Error("Run the current query, choose a frame, and select a judgment.")
        append_judgment(ROOT / "metadata/human_judgments.csv", state[0], record, value)
        return "Judgment saved.", None

    def push_scene(composition):
        if not composition:
            return "Generate a composition first."
        try:
            data = json.loads(Path(composition).read_text(encoding="utf-8"))
            result = send_to_blender(data["boxes"])
        except (OSError, RuntimeError, ValueError, KeyError, StopIteration) as error:
            return f"Blender connection failed. {error}"
        return f"Blender received {result['count']} meshes for {len(result['rooms'])} spatial nodes."

    generated = EXPORT_ROOT / "interactive"
    generated.mkdir(parents=True, exist_ok=True)
    # 使用原生 Blocks 组件；视觉样式集中到 exhibition.css。
    # 课堂演示只连接已经人工审核过的楼梯场景，不从新检索结果推断可玩几何。
    playable_mode = "Playable Pixel Architecture"
    montage_mode = "2D Cinematic Montage"
    world_url = "http://127.0.0.1:7875/"
    world_source = "cinema:filmgrab:frame_0003"
    world_hint = "Search for **staircase**, then select **Generate Pixel World** to load the reviewed scene."
    world_fallback = (
        f'<a class="playable-fallback" href="{world_url}" target="_blank" rel="noopener">'
        'Open The Overlook Staircase in a new tab</a>'
    )

    def show_world(text, ranking_state):
        current_query = text.strip().casefold()
        if current_query != "staircase":
            return "", "No playable scene is linked to this query. Switch to **2D Cinematic Montage** to explore the results."
        if not ranking_state or ranking_state[0].casefold() != current_query:
            return "", "Select **Search archive** for staircase, wait for the retrieval results, then try again."
        if not any(row["image_id"] == world_source for row in ranking_state[1][1]["cinema"]):
            return "", "The reviewed staircase source is missing from this archive. Use the 2D montage or open the original prototype."
        # 这里加载固定来源的已验证场景，原有模型与检索排序保持原样。
        return (
            f'<iframe class="playable-frame" src="{world_url}" title="The Overlook Staircase playable world" '
            'allow="fullscreen" allowfullscreen></iframe>',
            "Loaded the reviewed *The Shining* scene · `cinema:filmgrab:frame_0003`."
        )

    def change_output(value):
        return gr.update(visible=value == playable_mode), gr.update(visible=value == montage_mode)

    with gr.Blocks(title="Fragments of Cinema", fill_width=True) as demo:
        gr.HTML(exhibition_header(archive.rows), elem_id="masthead", padding=False)
        state = gr.State()
        composition = gr.State()
        segment_state = gr.State()
        with gr.Row(elem_id="exhibition-grid"):
            with gr.Column(elem_id="research-controls", scale=2, min_width=0):
                gr.Markdown("## Research controls", elem_classes=["panel-heading"])
                query = gr.Textbox(value="staircase", label="Spatial concept",
                                   placeholder="e.g. narrow corridor")
                go = gr.Button("Search archive", variant="primary", elem_classes=["gold-button"])
                # 自动和手动策略只在启用构件试点时显示。
                if element_index is not None:
                    strategy = gr.Radio(["Auto","Spatial Concepts","Architectural Elements"],value="Auto",label="Query strategy")
                distance = gr.Slider(0, 100, value=0, step=1, label="Semantic Distance",
                                     elem_id="semantic-distance")
                gr.HTML('<div class="range-ends"><span>Closest match</span><span>Furthest rank</span></div>',
                        padding=False)
                seed = gr.Number(value=42, precision=0, label="Collage seed")
                mode = gr.Radio([RECTANGULAR, SILHOUETTES], value=SILHOUETTES, label="Montage Mode")
                # 限制来源与人物比例可单独调整。
                top_only = gr.Checkbox(label="Restrict montage to CLIP Top 5", value=False)
                include_people = gr.Checkbox(label="Include a scale figure when suitable", value=True)
                target_layers = gr.Slider(5,8,value=5,step=1,label="Target montage layers")
                regenerate = gr.Button("Regenerate study", elem_classes=["outline-button"])
                with gr.Accordion("Spatial vocabulary", open=False):
                    gr.Examples([[x["concept"]] for x in archive.words],
                                inputs=[query], examples_per_page=6)
            with gr.Column(elem_id="presentation-output", scale=8, min_width=0):
                gr.Markdown("## Spatial generation", elem_classes=["panel-heading"])
                output_mode = gr.Radio([playable_mode, montage_mode], value=playable_mode,
                                       label="Output mode", elem_id="presentation-mode")
                with gr.Group(elem_id="playable-study") as playable_group:
                    gr.Markdown("Click inside the scene. **WASD** to walk, drag to orbit, scroll to zoom.")
                    with gr.Row(elem_id="playable-actions"):
                        explore = gr.Button("Generate Pixel World", variant="primary", elem_classes=["gold-button"])
                        gr.HTML(world_fallback, padding=False)
                    world_status = gr.Markdown(world_hint)
                    world_frame = gr.HTML(padding=False)
                with gr.Group(visible=False, elem_id="montage-study") as montage_group:
                    gr.Markdown("## Spatial montage", elem_classes=["panel-heading"])
                    # 把原始图与实验预览放在控制项下方，两个画面直接对照。
                    with gr.Row(elem_id="pixel-controls"):
                        pixel_toggle = gr.Checkbox(label="Pixel Mode · visual experiment", value=False)
                        pixel_size = gr.Dropdown(list(BLOCK_SIZES),value=8,label="Pixel block size (px)",
                                                 interactive=True,allow_custom_value=False)
                    gr.Markdown("Pixel Mode updates the right-hand preview. The original montage stays on the left.",
                                elem_classes=["stage-hint"])
                    with gr.Row(elem_id="pixel-montage-pair"):
                        with gr.Column(min_width=0,elem_classes=["pixel-montage-tile"]):
                            gr.Markdown("### Original Montage")
                            collage = gr.Image(label="Original Montage",show_label=False,interactive=False,
                                               height="auto",buttons=["fullscreen","download"],
                                               elem_classes=["exhibition-image"],elem_id="original-montage")
                        pixel_view = pixel_preview()
                    bind_comparison(pixel_toggle,pixel_size,composition,pixel_view)
                    montage_sources = gr.Markdown()
                    selected = gr.Gallery(label="Original CLIP distance window", columns=3, rows=1,
                                          height="auto", preview=False, object_fit="cover",
                                          elem_classes=["exhibition-gallery", "selected-gallery"])
            with gr.Column(elem_id="image-archive", scale=4, min_width=0):
                gr.Markdown("## Cinematic archive", elem_classes=["panel-heading"])
                top = gr.Gallery(label="Closest matches · cosine similarity", columns=2, rows=3,
                                 height="auto", object_fit="cover", preview=False,
                                 elem_classes=["exhibition-gallery", "archive-gallery"])
                references = gr.Gallery(label="Architectural references", columns=2,
                                        elem_classes=["exhibition-gallery"],
                                        visible=any(row["dataset"] == "reference" for row in archive.rows))
                with gr.Accordion("Ranked metadata and source credits", open=False,
                                  elem_id="ranked-metadata"):
                    table = gr.Dataframe(headers=["Dataset", "Rank", "Filename", "Cosine similarity",
                                                  "Image concept", "Film title", "Source"],
                                         interactive=False)
        # 剪影检查与人工修正保留在同一页面，同时保留原来的构图与建筑区。
        # 每个阶段使用独立标题与等高图框，不在图像上叠盖标签。
        with gr.Group(visible=False, elem_id="source-fragments", elem_classes=["research-study"]) as segment_panel:
            gr.Markdown("## Source Fragments", elem_classes=["panel-heading"])
            segment_note = gr.Markdown()
            fragment_id = gr.Dropdown(label="Selected source frame", choices=[], interactive=True,
                                      elem_id="source-fragment-select")
            fragment_summary = gr.Markdown(elem_id="source-fragment-summary")
            with gr.Row(elem_id="source-stage-grid"):
                with gr.Column(min_width=0, elem_classes=["source-stage"]):
                    gr.Markdown("### 1. Original Film Still")
                    fragment_original = gr.Image(label="Original Film Still", show_label=False,
                                                 interactive=False, height=255)
                    gr.Markdown("Click an object in the still to refine its mask.", elem_classes=["stage-hint"])
                with gr.Column(min_width=0, elem_classes=["source-stage"]):
                    gr.Markdown("### 2. SAM Segmentation Mask")
                    fragment_mask = gr.Image(label="SAM Segmentation Mask", show_label=False,
                                             interactive=False, height=255)
                with gr.Column(min_width=0, elem_classes=["source-stage"]):
                    gr.Markdown("### 3. Transparent Cutout")
                    fragment_cutout = gr.Image(label="Transparent Cutout", show_label=False,
                                               interactive=False, height=255, elem_classes=["alpha-preview"])
                with gr.Column(min_width=0, elem_classes=["source-stage"]):
                    gr.Markdown("### 4. Final Montage Layer")
                    fragment_layer = gr.Image(label="Final Montage Layer", show_label=False,
                                              interactive=False, height=255, elem_classes=["alpha-preview"])
            with gr.Accordion("Technical Details", open=False, elem_id="source-technical"):
                fragment_note = gr.Markdown(elem_id="source-technical-note")
            cutout_downloads = gr.File(label="Masks, cutouts and five-stage diagnostic PNG",
                                      file_count="multiple", interactive=False)
        if element_index is not None:
            from element_retrieval.panel import make_panel
            element_panel,element_components = make_panel(element_index)
        with gr.Row(elem_id="architecture"):
            with gr.Column(scale=7, min_width=0):
                gr.Markdown("## Architectural translation", elem_classes=["panel-heading"])
                spatial = gr.Image(label="Axonometric preview", show_label=False, interactive=False,
                                   height="auto", buttons=["fullscreen", "download"],
                                   elem_classes=["exhibition-image", "architecture-image"])
            with gr.Column(scale=3, min_width=0, elem_id="architecture-actions"):
                status = gr.Markdown(elem_id="composition-note")
                push = gr.Button("Send to Blender", elem_classes=["outline-button"])
                blender_status = gr.Markdown(elem_id="blender-status")
                # 导出区使用新名称，文件及格式保持兼容。
                downloads = gr.File(label="Fragments of Cinema · Study exports · PNG / OBJ / JSON / CSV", file_count="multiple",
                                    interactive=False, elem_id="study-exports")
        # 并列显示基于最高排名的零距离模型，以及当前偏移后的模型。
        with gr.Group(elem_classes=["research-study"]):
            gr.Markdown("## CLIP baseline vs. semantic shift", elem_classes=["panel-heading"])
            with gr.Row():
                baseline_view = gr.Image(label="Baseline · top three CLIP matches at distance 0",
                                         interactive=False, elem_classes=["exhibition-image"])
                shifted_view = gr.Image(label="Current · shifted composition",
                                        interactive=False, elem_classes=["exhibition-image"])
            comparison_note = gr.Markdown(elem_id="shift-notes")
        with gr.Group(elem_classes=["research-study"]):
            gr.Markdown("## Human vs AI comparison", elem_classes=["panel-heading"])
            gr.Markdown("Does the selected result convey the spatial concept you intended? "
                        "Choose a result to compare your judgment with its CLIP similarity score.")
            with gr.Row():
                with gr.Column():
                    review_image = gr.Dropdown(label="Retrieved frame", choices=[], interactive=True)
                    # 判断选项使用独立的深色样式，不影响其他单选控件。
                    judgment = gr.Radio(JUDGMENTS,label="Your judgment",interactive=True,elem_id="review-judgment")
                    review_submit = gr.Button("Record judgment", elem_classes=["outline-button"])
                    review_status = gr.Markdown()
                with gr.Column(min_width=0):
                    review_empty = gr.Markdown("**Frame under review**  \nSelect an image to preview.",
                                               elem_id="review-empty",elem_classes=["preview-empty"])
                    review_preview = gr.Image(label="Frame under review",interactive=False,visible=False,
                                              elem_id="review-preview",elem_classes=["exhibition-image"])
        # 旧版启动不加载试点模块或面板。
        if pilot is not None:
            pilot.attach(query,state,composition)
        gr.HTML("""
        <section class="methodology">
          <h2>Research methodology</h2>
          <ol aria-label="Research pipeline">
            <li>Datasets</li><li>CLIP analysis</li><li>Semantic shift</li>
            <li>Spatial translation</li><li>Architecture</li>
          </ol>
          <p>CLIP ranks the film stills. Moving Semantic Distance changes which ranks enter the montage.
             The project’s design rules turn those associations into room dimensions, openings and connections.</p>
        </section>
        """, elem_id="methodology", padding=False)
        # 改写查询时清空场景，避免上一轮的楼梯被误认为新查询的结果。
        output_mode.input(change_output, [output_mode], [playable_group, montage_group], queue=False, api_name=False)
        explore.click(show_world, [query, state], [world_frame, world_status], queue=False, api_name=False)
        query.input(lambda: ("", world_hint), None, [world_frame, world_status], queue=False, api_name=False)
        inputs = [query,distance,seed,state,mode,top_only,include_people,target_layers]
        outputs = [state,top,selected,references,table,status,collage,spatial,downloads,composition,blender_status,baseline_view,shifted_view,comparison_note,review_image,review_preview,judgment,review_status,review_empty,
                   segment_state,segment_panel,fragment_id,fragment_original,fragment_mask,fragment_cutout,fragment_layer,
                   fragment_summary,fragment_note,segment_note,montage_sources,cutout_downloads]
        # 普通版的组件输入输出完全保留；构件试点额外返回对照表。
        strategy_events = ()
        if element_index is not None:
            inputs.append(strategy)
            outputs.extend([element_panel,*element_components])
            strategy_events = (strategy.input,)
        for event in (go.click, query.submit, distance.release, regenerate.click, mode.input, top_only.input, include_people.input, target_layers.release, *strategy_events):
            event(update, inputs, outputs, concurrency_id="render", show_progress="full",
                  show_progress_on=[top, collage, spatial])
        demo.load(update, inputs, outputs, concurrency_id="render", show_progress="full",
                  show_progress_on=[top, collage, spatial])
        # 优先锁定当前检索批次，避免在改查询时应用旧的点提示。
        fragment_id.input(fragment_preview, [fragment_id, segment_state],
                          [fragment_original, fragment_mask, fragment_cutout, fragment_layer, fragment_summary, fragment_note],
                          concurrency_id="render", api_name=False)
        fragment_original.select(refine_fragment, [fragment_id, segment_state],
                                 [segment_state, collage, downloads, composition, spatial, shifted_view, comparison_note, status, fragment_mask,
                                  fragment_cutout, fragment_layer, fragment_summary, fragment_note, segment_note, montage_sources, cutout_downloads],
                                 show_progress="full", concurrency_id="render", api_name=False)
        # 人工评价不会改写 CLIP 分数或自动触发生成。
        review_image.input(show_review, [review_image, state], [review_preview, judgment, review_status, review_empty],
                            concurrency_id="render", api_name=False)
        review_submit.click(save_review, [query, review_image, judgment, state], [review_status, judgment],
                            concurrency_id="render", api_name=False)
        push.click(push_scene, [composition], [blender_status], concurrency_id="render", api_name=False)
    return demo

def main():
    # 默认直接读取 Downloads 里的原始数据，也可传入其他目录。
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--film-dir", type=Path, default=None)
    parser.add_argument("--reference-dir", type=Path, default=ROOT/"references")
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--port", type=int, default=7860)
    parser.add_argument("--examples", action="store_true")
    parser.add_argument("--research-demos", action="store_true")
    parser.add_argument("--montage-demos", action="store_true")
    parser.add_argument("--element-aware", action="store_true")
    parser.add_argument("--dataset-pilot", action="store_true",
                        help="Enable the separate three-dataset research pilot.")
    args = parser.parse_args()
    os.chdir(PACKAGE_ROOT)  # Gradio 从项目根目录读取已生成的导出，不依赖启动位置。
    cache = Path(os.environ.get("HF_HUB_CACHE", Path(os.environ.get("HF_HOME", Path.home()/".cache/huggingface"))/"hub"))
    candidates = sorted(cache.glob("models--laion--CLIP-ViT-B-32-laion2B-s34B-b79K/snapshots/*/open_clip_model.safetensors"))
    checkpoint = args.checkpoint or next((p for p in candidates if p.is_file()), None)
    film_dir = (args.film_dir or DEFAULT_FILM_DIR).expanduser().resolve()
    pilot = None
    if args.dataset_pilot or args.element_aware:
        from dataset_pilot.interface import PILOT, Pilot

        class PilotArchive(Archive):
            # 将新增的参考向量写入试点目录，不更改主项目数据。
            reference_cache_dir = PILOT/"cache"

        archive = PilotArchive(film_dir,PILOT/"references",checkpoint,expand=args.film_dir is None)
        cache_tag=f"{MODEL}:{TAG}:{open_clip.__version__}:{checkpoint}"
        if checkpoint:
            cache_tag += f":{checkpoint.stat().st_mtime_ns}"
        pilot = Pilot(archive,csv_rows,cache_tag)
    else:
        archive = Archive(film_dir, args.reference_dir.expanduser().resolve(), checkpoint,
                          expand=args.film_dir is None)
    if args.montage_demos:
        # 固定查询、距离和构图种子，演示使用真实检索结果。
        for query in ("isolation", "openness", "tension"):
            directory = EXPORT_ROOT/"spatial_scene_demos"/query
            ranking = archive.rank(query)
            files, selected = render(query, 0, 42, ranking, directory)
            # 隔离案例对照旧蒙版：只展示确实被新版过滤规则拒绝的区域。
            previous = EXPORT_ROOT/"object_montage_demos/isolation/composition-29820a9d5ccb.json"
            rejected = []
            if query=="isolation" and previous.exists():
                rejected = [f for f in json.loads(previous.read_text())["fragments"]
                            if f["label"] in {"window","arch"} and Path(f["mask"]).exists()
                            and any(r["image_id"] == f["image_id"] for r in selected)]
            fragments, errors, _, debug = segment_selected(files,selected,ranking[1]["cinema"],rejected)
            if not files[0]:
                raise SystemExit(f"{query}: {errors}")
            print(query, files[0], [(f["rank"],f["label"]) for f in fragments],debug,flush=True)
        return
    if args.research_demos:
        # 每个概念固定种子，输出零距离和偏移结果供重复比较。
        for query in ("isolation", "openness", "tension"):
            ranking = archive.rank(query)
            for distance in (0, 65):
                render(query, distance, 42, ranking,
                       EXPORT_ROOT/"research_demos"/query/f"distance-{distance:02d}")
        return
    if args.examples:
        for query, distance in [("loneliness",0),("freedom",50),("confusion",100)]:
            _, selected = render(query, distance, 42, archive.rank(query), EXPORT_ROOT/"expanded_examples"/query)
            print(query, [(r["filename"],r["rank"],round(r["score"],3)) for r in selected], flush=True)
        return
    # 新入口复用三个试点数据集，旧进程不需要重启。
    element_index = None
    if args.element_aware:
        from element_retrieval.engine import ElementIndex
        element_index = ElementIndex()
    demo = build_app(archive,pilot,element_index)
    # Gradio 6 在启动时接收主题与独立样式表。
    theme = gr.themes.Base(
        primary_hue=gr.themes.colors.amber,
        neutral_hue=gr.themes.colors.neutral,
        font=["Inter", "Arial", "sans-serif"],
        font_mono=["IBM Plex Mono", "Menlo", "monospace"],
    )
    demo.launch(server_name="127.0.0.1", server_port=args.port, share=False,
                theme=theme, css_paths=ROOT / "exhibition.css")

if __name__ == "__main__":
    main()
