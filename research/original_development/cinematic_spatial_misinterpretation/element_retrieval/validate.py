"""记录六项查询及人工判定机制，避免向实际人工日志写入测试记录。"""
from pathlib import Path
from tempfile import TemporaryDirectory
import csv
import json
import sys

from gradio_client import Client
from PIL import Image,ImageDraw,ImageOps,ImageFilter

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
from element_retrieval.engine import ElementIndex, query_target
from object_montage import load_frame


def run():
    # 这里是助手对影片的可见证据复核，不伪造独立人类评分。
    baseline=json.loads((ROOT/"semantic_rankings.json").read_text())
    ranks=json.loads((ROOT/"element_rankings.json").read_text())
    client=Client("http://127.0.0.1:7870",verbose=False)
    sheet=Image.new("RGB",(1500,1040),"#29241f")
    draw=ImageDraw.Draw(sheet)
    records,per_frame=[],[]
    for i,query in enumerate(("staircase","doorway","corridor","column","isolation","openness")):
        out=client.predict(query,0,42,"Segmentation-based collage",False,True,5,"Auto",api_name="/update")
        files={Path(p).suffix:Path(p) for p in out[7]}
        data=json.loads(files[".json"].read_text())
        target=query_target(query,"Auto")
        fragments=data["fragments"]
        if target:
            assert data["element_retrieval"]["target"]==target
            assert fragments and all(f["label"]==target and f["element_verification"] for f in fragments)
            assert {f["fragment_id"] for f in fragments}=={n["fragment_id"] for n in data["spatial_graph"]["nodes"]}
            # 用相同源图裁切验证 RGB 未被替换。
            for item in fragments:
                with Image.open(item["cutout"]) as cutout,Image.open(item["mask"]) as mask:
                    bbox=mask.filter(ImageFilter.GaussianBlur(.55)).getbbox()
                    original=load_frame(item["provenance"]["path"]).crop(bbox)
                    assert original.tobytes()==cutout.convert("RGB").tobytes()
            if target=="staircase":
                assert fragments[0]["image_id"]=="cinema:filmgrab:frame_0003"
            reviewed=ElementIndex().reviewed[target]
            before=sum(reviewed.get(r["image_id"],{}).get("present") is True for r in baseline[query][:5])
            after=sum(r["status"]=="Verified" for r in ranks[query][:5])
            for mode,rows in (("semantic",baseline[query][:5]),("element-aware",ranks[query][:5])):
                for pos,r in enumerate(rows,1):
                    evidence=reviewed.get(r["image_id"],{})
                    per_frame.append(dict(query=query,mode=mode,position=pos,clip_rank=r["rank"],image_id=r["image_id"],
                                          film_title=r["film_title"],filename=r["filename"],source=r["source"],
                                          assistant_visual_outcome=("present" if evidence.get("present") is True else
                                              "absent" if evidence.get("present") is False else "not confirmed"),
                                          assessment_note=evidence.get("note","No conclusive affirmative visual review"),
                                          clip_cosine=r["score"]))
            records.append(dict(query=query,semantic_visible_positives=before,element_visible_positives=after,
                                denominator=5,independent_human_review="pending",
                                target_in_montage=True,fragment_count=len(fragments),
                                clip_source_ranks=" ".join(str(f["rank"]) for f in fragments)))
        else:
            assert "element_retrieval" not in data
            assert out[1][0]["caption"].startswith("#01")
            records.append(dict(query=query,semantic_visible_positives="",element_visible_positives="",denominator="",
                                independent_human_review="not applicable",target_in_montage="semantic mode",
                                fragment_count=len(fragments),clip_source_ranks=" ".join(str(f["rank"]) for f in fragments)))
        # 放置真实服务器输出用于目视核对。
        x,y=i%2*750,i//2*346
        draw.text((x+12,y+4),query.upper(),fill="#e6c89b",font_size=20)
        with Image.open(out[5]) as im:
            sheet.paste(ImageOps.contain(im.convert("RGB"),(720,307)),(x+10,y+29))
        print(query,records[-1],flush=True)
    missing=client.predict("window",0,42,"Segmentation-based collage",False,True,5,"Architectural Elements",api_name="/update")
    assert missing[5] is None and any("No verified target mask" in v for v in missing if isinstance(v,str))
    overridden=client.predict("staircase",0,42,"Segmentation-based collage",False,True,5,"Spatial Concepts",api_name="/update")
    assert overridden[1][0]["caption"].startswith("#01")
    with TemporaryDirectory() as d:
        index=ElementIndex()
        index.journal=Path(d)/"test-confirmations.jsonl"
        # 使用临时日志测试真值覆盖；没有把测试输入登记为真实人工审核。
        row=baseline["staircase"][1]
        index.confirm("staircase",row["image_id"],"Absent")
        assert index.rank("staircase",[row])[0]["status"]=="Not Detected"
        index.confirm("staircase",row["image_id"],"Present",point=[400,214])
        checked=index.rank("staircase",[row])[0]
        assert checked["status"]=="Verified" and checked["verification_origin"]=="User"
    for name,rows in (("validation.csv",records),("visual_review_top5.csv",per_frame)):
        with (ROOT/name).open("w",newline="",encoding="utf-8-sig") as f:
            writer=csv.DictWriter(f,list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    sheet.save(ROOT/"six-query-results.jpg",quality=93)

if __name__=="__main__":
    run()
