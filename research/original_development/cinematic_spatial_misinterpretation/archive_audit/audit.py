"""只读核查档案，并把结果写入独立审计目录。"""
import csv
import hashlib
import itertools
import json
from collections import Counter
from pathlib import Path
import sys

from PIL import Image, ImageDraw, ImageOps

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from app import Archive, EXTENSIONS, MODEL, TAG, csv_rows, open_clip, torch
from architectural_translation import geometry

DOWNLOADS = Path.home() / "Downloads"
DATASETS = {
    "cinema": DOWNLOADS / "cinematic_spatial_fragments_dataset/images",
    "simple_candidate": DOWNLOADS / "film_stills_simple_dataset/images",
    "filmgrab_candidate": DOWNLOADS / "filmgrab_cinematic_frames_dataset/images",
    "reference": HERE.parent / "references",
}
QUERIES = ("isolation", "openness", "tension", "fragmentation")

def write_csv(name, rows, fields=None):
    # 保留原始字段值；空来源保持为空。
    with (HERE/name).open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=fields or list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

def scan(dataset, directory):
    # 校验文件能完整解码，同时计算字节、像素和感知哈希。
    metadata = {}
    for path in [*sorted(directory.parent.glob("*metadata*.csv")), directory/"metadata.csv"]:
        metadata.update({r.get("filename"):r for r in csv_rows(path)})
    rows, invalid = [], []
    for path in sorted(directory.glob("*")):
        if not path.is_file() or path.suffix.lower() not in EXTENSIONS:
            continue
        try:
            with Image.open(path) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
                small = image.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
        except (OSError, ValueError):
            invalid.append(path.name)
            continue
        dhash = sum((small.getpixel((x,y)) > small.getpixel((x+1,y))) << (y*8+x)
                    for y in range(8) for x in range(8))
        meta = metadata.get(path.name, {})
        rows.append(dict(dataset=dataset, filename=path.name, width=image.width, height=image.height,
                         film_title=meta.get("film_title",""), source=meta.get("source_page","") or meta.get("source_url",""),
                         usage=meta.get("license_or_usage_notes",""), review=meta.get("review_status",""),
                         category=meta.get("spatial_category",""),
                         byte_sha=hashlib.sha256(path.read_bytes()).hexdigest(),
                         pixel_sha=hashlib.sha256(f"{image.size}".encode()+image.tobytes()).hexdigest(),
                         dhash=f"{dhash:016x}"))
    return rows, invalid

class ReadOnlyArchive(Archive):
    def load_image_vectors(self, checkpoint):
        # 复用应用的缓存键；缓存不存在时停止，避免写入原项目。
        digest = hashlib.sha256(f"{MODEL}:{TAG}:{open_clip.__version__}".encode())
        digest.update(str(checkpoint.resolve()).encode())
        digest.update(str(checkpoint.stat().st_mtime_ns).encode())
        for row in self.rows:
            digest.update(hashlib.sha256(Path(row["path"]).read_bytes()).digest())
        path = HERE.parent / "metadata" / f"embeddings-{digest.hexdigest()[:20]}.pt"
        return torch.load(path, map_location="cpu", weights_only=True)

def main():
    inventory, counts = [], {}
    for dataset, directory in DATASETS.items():
        rows, invalid = scan(dataset, directory)
        inventory.extend(rows)
        counts[dataset] = dict(valid=len(rows), invalid=invalid, unique_pixels=len({r["pixel_sha"] for r in rows}),
                               categories=Counter(r["category"] for r in rows),
                               missing_source=sum(not r["source"] for r in rows),
                               missing_title=sum(not r["film_title"] for r in rows),
                               usage=Counter(r["usage"] for r in rows), review=Counter(r["review"] for r in rows))
    write_csv("image_inventory.csv", inventory)
    duplicates = []
    for a,b in itertools.combinations(inventory,2):
        distance = (int(a["dhash"],16)^int(b["dhash"],16)).bit_count()
        kind = ("exact_file" if a["byte_sha"] == b["byte_sha"] else
                "exact_pixels" if a["pixel_sha"] == b["pixel_sha"] else
                "review_candidate" if distance <= 6 else "")
        if kind:
            duplicates.append(dict(a_dataset=a["dataset"], a_file=a["filename"],
                                   b_dataset=b["dataset"], b_file=b["filename"], kind=kind, dhash_distance=distance))
    write_csv("duplicate_pairs.csv",duplicates,["a_dataset","a_file","b_dataset","b_file","kind","dhash_distance"])
    checkpoint = next(Path.home().glob(".cache/huggingface/hub/models--laion--CLIP-ViT-B-32-laion2B-s34B-b79K/snapshots/*/open_clip_model.safetensors"))
    archive = ReadOnlyArchive(DATASETS["cinema"], DATASETS["reference"], checkpoint)
    matches, rooms = [], []
    # 固定距离为 0，对比相同数量的最高分图像与实际几何参数。
    for query in QUERIES:
        concept, ranked = archive.rank(query)
        films = ranked["cinema"]
        for r in films[:5]:
            matches.append(dict(query=query, **{k:r[k] for k in
                ("rank","image_id","filename","score","concept","concept_score","film_title","source")}))
        spaces, boxes = geometry(concept["rule"], films[:3])
        connections = [b for b in boxes if b["name"].startswith("connection_")]
        for i, space in enumerate(spaces):
            rooms.append(dict(query=query, rule=concept["rule"], room=i+1, **space,
                              next_walkway_length=connections[i]["size"][0] if i<2 else "",
                              next_walkway_width=connections[i]["size"][1] if i<2 else ""))
    write_csv("clip_top5.csv",matches)
    write_csv("geometry_comparison.csv",rooms)
    (HERE/"counts.json").write_text(json.dumps(counts,ensure_ascii=False,indent=2))
    # 联系表供人工判断空间特征；不将模型标签当成真值。
    films = [r for r in inventory if r["dataset"]=="cinema"]
    sheet = Image.new("RGB",(1250, len(films[::5])*177),"#191919")
    draw = ImageDraw.Draw(sheet)
    for i,row in enumerate(films):
        with Image.open(DATASETS["cinema"]/row["filename"]) as src:
            thumb = ImageOps.contain(ImageOps.exif_transpose(src).convert("RGB"),(242,147))
        x,y=(i%5)*250,(i//5)*177
        sheet.paste(thumb,(x+(250-thumb.width)//2,y))
        draw.text((x+5,y+151),row["filename"],fill="white")
    sheet.save(HERE/"active_archive.jpg",quality=91)

if __name__ == "__main__":
    main()
