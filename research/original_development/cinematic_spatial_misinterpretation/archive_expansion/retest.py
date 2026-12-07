"""对比旧版检索与扩展档案，并保留可复核的模型和参数。"""
import csv
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from app import Archive, DEFAULT_FILM_DIR, csv_rows, render
from PIL import Image, ImageDraw

QUERIES = ("isolation", "openness", "tension", "fragmentation")

def write_table(filename, rows):
    # 使用带 BOM 的 UTF-8，方便在表格软件中阅读。
    with (HERE/filename).open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

def metrics(groups):
    # 以图片 ID 而不是文件名消除跨来源命名碰撞。
    return dict(unique_top_five=len(set().union(*groups.values())),
                isolation_openness_overlap=len(groups["isolation"] & groups["openness"]))

def main():
    checkpoint = next(Path.home().glob(".cache/huggingface/hub/models--laion--CLIP-ViT-B-32-laion2B-s34B-b79K/snapshots/*/open_clip_model.safetensors"))
    archive = Archive(DEFAULT_FILM_DIR, HERE.parent/"references", checkpoint, expand=True)
    write_table("active_inventory.csv", archive.rows)
    before = csv_rows(HERE.parent/"archive_audit/clip_top5.csv")
    after, original_only, shapes, summaries = [], [], [], []
    sheet = Image.new("RGB", (1200, 650), "#191715")
    draw = ImageDraw.Draw(sheet)
    alias = archive.rank("spatial tension")
    assert archive.rank("tension") == alias and alias[0]["rule"] == "tension"
    for i, query in enumerate(QUERIES):
        word, ranked = archive.rank(query)
        films = ranked["cinema"]
        # 筛回原始 25 张，单独衡量扩容与查询别名所产生的变化。
        for source, target in [(films, after),
                               ([r for r in films if r["image_id"].count(":")==1], original_only)]:
            for rank,row in enumerate(source[:5],1):
                target.append(dict(query=query, rank=rank, image_id=row["image_id"],
                                   filename=row["filename"], score=row["score"], concept=row["concept"],
                                   concept_score=row["concept_score"], film_title=row["film_title"], source=row["source"]))
        location = HERE/"studies"/query
        files, _ = render(query, 0, 42, (word, ranked), location)
        data = json.loads(Path(files[3]).read_text())
        boxes, rooms = data["boxes"], data["rooms"]
        assert len(rooms)==3 and sum(b["name"].startswith("connection_") for b in boxes)==2
        shapes.append(Path(files[2]).read_bytes())
        summaries.append(dict(query=query, rule=word["rule"],
                              centre_span=rooms[2]["x"]-rooms[0]["x"], middle_offset=rooms[1]["y"],
                              middle_opening=rooms[1]["opening"], middle_height=rooms[1]["height"],
                              middle_rotation_radians=rooms[1]["angle"],
                              corridor_width=next(b["size"][1] for b in boxes if b["name"]=="connection_0"),
                              compression_walls=sum(b["name"].startswith("compression_wall_") for b in boxes)))
        x,y=(i%2)*600,(i//2)*325
        draw.text((x+18,y+13),query.upper(),fill="#eee4ce",font_size=21)
        with Image.open(files[1]) as image:
            sheet.paste(image.resize((580,284)),(x+10,y+38))
    assert len(set(shapes))==4 and summaries[2]["compression_walls"]==4 and summaries[3]["middle_rotation_radians"]!=0
    assert [r["rule"] for r in summaries]==list(QUERIES)
    write_table("top_five_before.csv",before)
    write_table("top_five_after.csv",after)
    write_table("top_five_original_with_alias.csv",original_only)
    write_table("geometry_metrics.csv",summaries)
    sheet.save(HERE/"geometry_comparison.png")
    result = {}
    for label, records in [("before",before),("original_with_alias",original_only),("after",after)]:
        groups = {q:{r["image_id"] for r in records if r["query"]==q} for q in QUERIES}
        result[label] = metrics(groups)
    result["active_images"] = len(archive.rows)
    (HERE/"comparison.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))

if __name__ == "__main__":
    main()
