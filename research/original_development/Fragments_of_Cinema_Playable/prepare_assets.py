"""只读提取已核实的阶梯资源，不执行新的模型推理。"""
from hashlib import sha256
import json
from pathlib import Path
import shutil
from PIL import Image,ImageOps

PROJECT=Path.home()/"Desktop/skills/Fragments_of_Cinema"
DEST=Path(__file__).resolve().parent/"dist/assets"
SOURCE_ID="cinema:filmgrab:frame_0003"

def main():
    # 使用元素检索生成且包含审核楼梯框的作品。
    exports=PROJECT/"05_Exports/Generated/interactive"
    for path in sorted(exports.glob("*/composition-*.json")):
        record=json.loads(path.read_text())
        if record.get("query")!="staircase":
            continue
        frag=next((f for f in record.get("fragments",[]) if f["image_id"]==SOURCE_ID
                   and f["label"]=="staircase" and f["method"]=="Reviewed box → SAM"),None)
        if frag and Path(frag["mask"]).is_file():
            break
    else:
        raise SystemExit("Reviewed staircase composition not found.")
    frame=Path(frag["provenance"]["path"])
    mask=Path(frag["mask"])
    shutil.copy2(frame,DEST/"source-still.jpg")
    shutil.copy2(mask,DEST/"reviewed-mask.png")
    shutil.copy2(frag["cutout"],DEST/"stair-cutout.png")
    graph=record["spatial_graph"]
    (DEST/"spatial-graph.json").write_text(json.dumps(graph,ensure_ascii=False,indent=2))
    # 在蒙版内选取踢面纹理，不取相邻墙面、人物或室内背景。
    with Image.open(frame) as i,Image.open(mask) as m:
        box=(420,198,444,265)
        assert m.crop(box).histogram()[255]/((box[2]-box[0])*(box[3]-box[1]))>.95
        texture=ImageOps.exif_transpose(i).convert("RGB").crop(box)
        texture=texture.resize((16,32),Image.Resampling.NEAREST)
        texture.save(DEST/"tread-texture.png")
    provenance=frag["provenance"]
    data=dict(id=SOURCE_ID,film=provenance["film_title"],category=frag["label"],
              fragment_id=frag["fragment_id"],source=provenance["source"],image_url=provenance["source_url"],
              usage=provenance["usage"],prompt=frag["prompt"],mask_sha256=sha256(mask.read_bytes()).hexdigest(),
              coverage=frag["metrics"]["coverage"],texture_crop=box,
              rule="A reviewed staircase fragment becomes a stepped connector. Cutout aspect and graph scale set its relative width; risers, floor height, passage and collision are authored.")
    (DEST/"source.json").write_text(json.dumps(data,indent=2,ensure_ascii=False))
    print(data)

if __name__=="__main__":
    main()
