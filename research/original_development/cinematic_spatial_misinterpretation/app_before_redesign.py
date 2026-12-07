"""本地电影场景检索、拼贴与三维空间生成。"""
import argparse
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

from architectural_translation import export_obj, geometry, preview
from blender_link import send_to_blender

ROOT = Path(__file__).resolve().parent
MODEL = "ViT-B-32"
TAG = "laion2b_s34b_b79k"
EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

def csv_rows(path):
    if not path.is_file():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def inventory(directory, dataset):
    # 优先保留原始档案的 ID 与来源信息，并跳过无法解码的图片。
    metadata = {r.get("filename"): r for r in
                csv_rows(directory.parent / "metadata.csv") + csv_rows(directory / "metadata.csv")}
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
                         usage=original.get("license_or_usage_notes", "")))
    return rows

class Archive:
    def __init__(self, film_dir, reference_dir, checkpoint):
        self.rows = inventory(film_dir, "cinema") + inventory(reference_dir, "reference")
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
        # 用图像内容和模型权重标识缓存；替换图片后会重新计算。
        digest = hashlib.sha256(f"{MODEL}:{TAG}:{open_clip.__version__}".encode())
        if checkpoint:
            digest.update(str(checkpoint.resolve()).encode())
            digest.update(str(checkpoint.stat().st_mtime_ns).encode())
        for row in self.rows:
            digest.update(hashlib.sha256(Path(row["path"]).read_bytes()).digest())
        folder = ROOT / "metadata"
        folder.mkdir(exist_ok=True)
        target = folder / f"embeddings-{digest.hexdigest()[:20]}.pt"
        if target.exists():
            print(f"读取缓存：{target.name}", flush=True)
            return torch.load(target, map_location="cpu", weights_only=True)
        print(f"编码 {len(self.rows)} 张图像，设备 {self.device}", flush=True)
        vectors = []
        for i in range(0, len(self.rows), 8):
            batch = []
            for row in self.rows[i:i+8]:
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
    draw.text((25,705), "CINEMATIC SPATIAL MISINTERPRETATION   /   SOURCE RANKS SHOWN ABOVE",
              fill="#e1d3b7", font=ImageFont.load_default())
    return canvas

def render(query, distance, seed, ranking, output_dir):
    word, ranked = ranking
    films = ranked["cinema"]
    distance, seed = int(distance), int(seed)
    # 在排序列表中移动三图窗口；距离是归一化的排名位置。
    start = (len(films)-3) * distance // 100
    selected = films[start:start+3]
    rooms, boxes = geometry(word["rule"], selected)
    output_dir.mkdir(parents=True, exist_ok=True)
    collage_path = output_dir / "collage.png"
    preview_path = output_dir / "axonometric.png"
    obj_path = output_dir / "architecture.obj"
    json_path = output_dir / "composition.json"
    csv_path = output_dir / "ranked_results.csv"
    generate_collage(selected, seed).save(collage_path)
    preview(boxes).save(preview_path)
    export_obj(boxes, obj_path)
    json_path.write_text(json.dumps(dict(query=query, semantic_distance=distance, seed=seed,
                                        model=f"{MODEL}/{TAG}", query_concept=word,
                                        selected=selected, rooms=rooms, boxes=boxes),
                                    ensure_ascii=False, indent=2), encoding="utf-8")
    chosen = {r["image_id"] for r in selected}
    records = [{**row, "selected": row["image_id"] in chosen}
               for rows in ranked.values() for row in rows]
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    return [str(p) for p in (collage_path, preview_path, obj_path, json_path, csv_path)], selected

def build_app(archive):
    def search(query):
        query = query.strip()
        if not query:
            raise gr.Error("Enter an architectural concept.")
        return query, archive.rank(query)

    def update(query, distance, seed, state):
        query = query.strip()
        if not state or query != state[0]:
            state = search(query)
        word, ranked = state[1]
        destination = Path(tempfile.mkdtemp(prefix="study-", dir=generated))
        files, selected = render(query, distance, seed, state[1], destination)

        def gallery(rows):
            # 传递缩略图给 Gradio，源图目录仍只由应用读取。
            items = []
            for row in rows:
                with Image.open(row["path"]) as img:
                    thumb = ImageOps.exif_transpose(img).convert("RGB")
                    thumb.thumbnail((540, 360))
                items.append((thumb, f"#{row['rank']} · {row['filename']} · {row['score']:.3f}"))
            return items

        table = [[row[k] for k in ("dataset","rank","filename","score","concept","film_title","source")]
                 for rows in ranked.values() for row in rows]
        ranks = ", ".join(f"#{row['rank']}" for row in selected)
        status = f"Composition uses cinema ranks **{ranks}**. Design rule **{word['rule']}** from **{word['concept']}**."
        return (state, gallery(ranked["cinema"][:6]), gallery(selected), gallery(ranked["reference"][:6]),
                table, status, files[0], files[1], files, str(destination / "composition.json"), "")

    def push_scene(composition):
        if not composition:
            return "Generate a composition first."
        try:
            data = json.loads(Path(composition).read_text(encoding="utf-8"))
            result = send_to_blender(data["boxes"])
        except (OSError, RuntimeError, ValueError, KeyError, StopIteration) as error:
            return f"Blender connection failed. {error}"
        return f"Blender received {result['count']} meshes for three rooms."

    generated = ROOT / "outputs" / "interactive"
    generated.mkdir(parents=True, exist_ok=True)
    # 三列分别组织输入、机器检索和设计产出。
    with gr.Blocks(title="Cinematic Spatial Misinterpretation") as demo:
        gr.Markdown("# CINEMATIC SPATIAL MISINTERPRETATION\n"
                    "*How does machine interpretation transform cinematic space?*")
        state = gr.State()
        composition = gr.State()
        with gr.Row():
            with gr.Column(scale=3):
                query = gr.Textbox(value="loneliness", label="Spatial concept")
                distance = gr.Slider(0,100,value=0,step=1,label="Semantic Distance")
                seed = gr.Number(value=42,precision=0,label="Collage seed")
                go = gr.Button("Search", variant="primary")
                regenerate = gr.Button("Regenerate")
                gr.Examples([[x["concept"]] for x in archive.words], inputs=[query], examples_per_page=6)
                gr.Markdown("Higher distance moves the selection towards lower CLIP ranks. "
                            "The three selected frames influence room dimensions through authored design rules.")
            with gr.Column(scale=5):
                top = gr.Gallery(label="Top cinema matches", columns=3, height=300)
                selected = gr.Gallery(label="Frames used in the composition", columns=3, height=175)
                references = gr.Gallery(label="Architectural references", columns=3,
                                        visible=any(row["dataset"] == "reference" for row in archive.rows))
            with gr.Column(scale=5):
                status = gr.Markdown()
                collage = gr.Image(label="Spatial montage", interactive=False)
                spatial = gr.Image(label="Axonometric preview", interactive=False)
                downloads = gr.File(label="Export PNG, OBJ, JSON and CSV", file_count="multiple")
                push = gr.Button("Send to Blender")
                blender_status = gr.Markdown()
        with gr.Accordion("Ranked metadata and source credits", open=False):
            table = gr.Dataframe(headers=["Dataset","Rank","Filename","Cosine similarity","Image concept",
                                          "Film title","Source"], interactive=False)
        inputs = [query,distance,seed,state]
        outputs = [state,top,selected,references,table,status,collage,spatial,downloads,composition,blender_status]
        for event in (go.click, query.submit, distance.release, regenerate.click):
            event(update, inputs, outputs, concurrency_id="render")
        demo.load(update, inputs, outputs, concurrency_id="render")
        push.click(push_scene, [composition], [blender_status], concurrency_id="render", api_name=False)
    return demo

def main():
    # 默认直接读取 Downloads 里的原始数据，也可传入其他目录。
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--film-dir", type=Path, default=Path.home()/"Downloads/cinematic_spatial_fragments_dataset/images")
    parser.add_argument("--reference-dir", type=Path, default=ROOT/"references")
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--port", type=int, default=7860)
    parser.add_argument("--examples", action="store_true")
    args = parser.parse_args()
    os.chdir(ROOT)  # 从任意终端目录启动时也能导出 Gradio 文件。
    cache = Path(os.environ.get("HF_HUB_CACHE", Path(os.environ.get("HF_HOME", Path.home()/".cache/huggingface"))/"hub"))
    candidates = sorted(cache.glob("models--laion--CLIP-ViT-B-32-laion2B-s34B-b79K/snapshots/*/open_clip_model.safetensors"))
    checkpoint = args.checkpoint or next((p for p in candidates if p.is_file()), None)
    archive = Archive(args.film_dir.expanduser().resolve(), args.reference_dir.expanduser().resolve(), checkpoint)
    if args.examples:
        for query, distance in [("loneliness",0),("freedom",50),("confusion",100)]:
            _, selected = render(query, distance, 42, archive.rank(query), ROOT/"outputs/examples"/query)
            print(query, [(r["filename"],r["rank"],round(r["score"],3)) for r in selected], flush=True)
        return
    demo = build_app(archive)
    demo.launch(server_name="127.0.0.1", server_port=args.port, share=False)

if __name__ == "__main__":
    main()
