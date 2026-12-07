"""从现有审核记录复制三个来源，保留模型缓存和档案原件。"""
import csv
import hashlib
import json
from pathlib import Path
import shutil
from PIL import Image

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parents[1] / "work/Fragments_of_Cinema_Presentation_7876"
OUT = ROOT / "dist/assets"
STUDY = ROOT.parent / "Fragments_of_Cinema_Playable/dist/assets"

def main():
    dataset = PROJECT / "02_Datasets/Cinematic_Frames"
    evidence = json.loads((PROJECT / "01_Project_Code/element_retrieval/reviewed_evidence.json").read_text())
    metadata = {row["image_id"]: row for row in csv.DictReader((dataset / "metadata.csv").open(encoding="utf-8-sig"))}
    graph = json.loads((STUDY / "spatial-graph.json").read_text())
    cache = PROJECT / "04_Model_Assets/Element_Cache/masks"
    records = {}
    for kind, number, position in [("staircase", "0003", [0,0,0]), ("corridor", "0048", [0,3,-6]), ("doorway", "0044", [0,3,-13])]:
        source_id = "cinema:filmgrab:frame_" + number
        review = evidence[kind][source_id]
        assert review["present"] and review["mask_reviewed"]
        candidate, info = next((path, info) for path in cache.glob("*/mask.json")
                               if (info := json.loads(path.read_text()))["label"] == kind
                               and info["prompt"] == review["box"] and info["method"] == "Reviewed box → SAM"
                               and info["metrics"]["valid"])
        fragment_id = hashlib.sha256((source_id+"|"+str(review["box"])).encode()).hexdigest()[:14]
        row = metadata[source_id]
        frame = next(dataset.glob("cinema_filmgrab_frame_"+number+"_*.jpg"), dataset/row["filename"])
        target = OUT / fragment_id
        target.mkdir(parents=True, exist_ok=True)
        shutil.copy2(frame,target/"still.jpg")
        shutil.copy2(candidate.parent/"mask.png",target/"mask.png")
        shutil.copy2(candidate.parent/"cutout.png",target/"cutout.png")
        with Image.open(target/"cutout.png") as cutout, Image.open(target/"mask.png") as mask, Image.open(frame) as still:
            assert still.size == mask.size == tuple(info["source_size"])
            # 只从审核轮廓内取色；透明的边缘与孔洞保留在检查用剪影中。
            thumbnail = cutout.resize((24,24),Image.Resampling.NEAREST)
            samples = [p[:3] for p in thumbnail.getdata() if p[3] >= 248]
            assert samples
            fallback = tuple(sorted(p[channel] for p in samples)[len(samples)//2] for channel in range(3))
            texture = Image.new("RGB",thumbnail.size)
            texture.putdata([p[:3] if p[3]>=248 else fallback for p in thumbnail.getdata()])
            texture.save(target/"texture.png")
            aspect = round(cutout.width/cutout.height,4)
        provenance = dict(film=row["film_title"], source_page=row["source_page"], image_url=row["image_url"],
                          rights=row["recorded_rights"], review=review["note"], method=info["method"],
                          prompt=review["box"], mask_coverage=info["metrics"]["coverage"],
                          mask_sha256=hashlib.sha256((target/"mask.png").read_bytes()).hexdigest(),
                          asset_directory=fragment_id)
        origin = next((n for n in graph["nodes"] if n["fragment_id"] == fragment_id), None)
        records[kind] = dict(source_id=source_id, fragment_id=fragment_id, architectural_type=kind,
                             position=position, rotation=0, scale=[1,1,1], connections={},
                             source_derived=dict(mask_aspect=aspect, graph_node=origin,
                                                 texture="Nearest-neighbor samples from reviewed cutout"),
                             authored=dict(rule={"staircase":"Stepped connector and lower deck",
                                                 "corridor":"Enclosed axial passage",
                                                 "doorway":"Portal and authored gallery room"}[kind]),
                             provenance=provenance)
    for a,b in [("staircase","corridor"),("corridor","doorway")]:
        records[a]["connections"]["end"] = {"fragment_id":records[b]["fragment_id"],"port":"start"}
        records[b]["connections"]["start"] = {"fragment_id":records[a]["fragment_id"],"port":"end"}
    layout=dict(schema_version=1, units="design units", entry=records["staircase"]["fragment_id"],
                fragments=list(records.values()))
    (OUT/"layout.json").write_text(json.dumps(layout,indent=2,ensure_ascii=False))
    print([(k,v["fragment_id"],v["provenance"]["film"]) for k,v in records.items()])

if __name__ == "__main__":
    main()
