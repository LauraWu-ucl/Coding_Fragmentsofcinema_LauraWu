"""在语义排序之外，用可审计的目标证据筛选影片。"""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import json
import re
from datetime import datetime, timezone

from PIL import ImageFilter
import torch
import object_montage as om

ROOT = Path(__file__).resolve().parent
AUTO, SEMANTIC, ELEMENT = "Auto", "Spatial Concepts", "Architectural Elements"
ALIASES = {
    "staircase": ("staircase","stairs","stairway","steps","grand staircase","monumental staircase"),
    "doorway": ("doorway","door","doors","doorways"),
    "corridor": ("corridor","hallway","corridors","passage","narrow corridor"),
    "column": ("column","columns","pillar","pillars"),
    "arch": ("arch","arches","archway"),
    "window": ("window","windows"),
    "wall": ("wall","walls"),
}
PROPOSALS = {
    "staircase":("staircase","flight of stairs"),
    "doorway":("doorway","door"),
    "corridor":("corridor","hallway"),
    "column":("column","pillar"),
    "arch":("arch","archway"),
    "window":("window",),
    "wall":("wall",),
}
LABELS = [phrase for phrases in PROPOSALS.values() for phrase in phrases]
CATEGORY = {word:key for key,words in PROPOSALS.items() for word in words}


def query_target(query, mode):
    # 自动模式只识别明确词组，不把抽象概念映射为物体。
    if mode==SEMANTIC:
        return None
    text=" ".join(re.findall(r"[a-z]+",query.casefold()))
    choices=sorted(((term,key) for key,terms in ALIASES.items() for term in terms),key=lambda x:-len(x[0]))
    return next((key for term,key in choices if text==term or
                 (mode==ELEMENT and f" {term} " in f" {text} ")),None)


@lru_cache(maxsize=1)
def model(yolo, clip):
    # 使用现有权重及专门的目标词表，模型候选绝不直接标为已核实。
    from ultralytics import YOLOE
    from ultralytics.nn.text_model import MobileCLIPTS
    y=YOLOE(str(yolo))
    encoder=MobileCLIPTS(torch.device("cpu"),weight=str(clip))
    with torch.inference_mode():
        features=encoder.encode_text(encoder.tokenize(LABELS)).reshape(1,len(LABELS),-1)
        y.set_classes(LABELS,y.model.model[-1].get_tpe(features))
    return y


def checkpoints():
    return (om.checkpoint("CSM_YOLOE",om.HOME/"yoloe-26s-seg.pt"),
            om.checkpoint("CSM_MOBILECLIP",om.HOME/"mobileclip2_b.ts"))


def image_key(row, version, weights, prompt=None):
    # 缓存绑定像素、模型版本和提示坐标，拒绝复用错误的目标轮廓。
    signature=[(str(p),p.stat().st_size,p.stat().st_mtime_ns) for p in weights]
    return sha256(Path(row["path"]).read_bytes()+repr((version,signature,prompt)).encode()).hexdigest()[:24]


def proposals(row):
    weights=checkpoints()
    root=ROOT/"cache"/"proposals"
    path=root/(image_key(row,("element-boxes-v1",LABELS),weights)+".json")
    with om.LOCK:
        if path.exists():
            return json.loads(path.read_text())
        frame=om.load_frame(row["path"])
        pred=model(*weights).predict(frame,device="cpu",imgsz=640,conf=.045,max_det=35,verbose=False)[0]
        found=[dict(category=CATEGORY[LABELS[int(i)]],label=LABELS[int(i)],confidence=c,box=b)
               for i,c,b in zip(pred.boxes.cls.tolist(),pred.boxes.conf.tolist(),pred.boxes.xyxy.tolist())]
        root.mkdir(parents=True,exist_ok=True)
        pending=path.with_suffix(".tmp")
        pending.write_text(json.dumps(found))
        pending.replace(path)
        return found


def target_cutout(row, target, box=None, point=None, *, manual=False):
    weight=om.sam_path()
    root=ROOT/"cache"/"masks"/image_key(row,("element-mask-v2",target),(weight,),(box,point))
    record=root/"mask.json"
    with om.LOCK:
        if record.exists():
            return {**json.loads(record.read_text()),"mask":str(root/"mask.png"),"cutout":str(root/"cutout.png"),"rank":row["rank"],"image_id":row["image_id"]}
        frame=om.load_frame(row["path"])
        if point is not None and not (0<=point[0]<frame.width and 0<=point[1]<frame.height):
            return None
        # 框限于目标而非整图。接近矩形的局部踏步需同时保留真实边缘。
        params={"bboxes":[box]} if box is not None else {"points":[list(point)],"labels":[1]}
        result=om.sam_model(weight).predict(frame,device="cpu",imgsz=512,retina_masks=True,verbose=False,**params)[0]
        if result.masks is None:
            return None
        from PIL import Image
        for raw in result.masks.data.cpu().numpy():
            mask=Image.fromarray((raw>.5).astype("uint8")*255).resize(frame.size,Image.Resampling.NEAREST)
            metrics=om.mask_metrics(mask)
            if not (0.002<=metrics["coverage"]<=.48 and metrics["fill"]<.96 and metrics["source_edges"]<3):
                continue
            if point is not None and not mask.getpixel(tuple(point)):
                continue
            if box is not None:
                # 拒绝远离提示框的掩码，避免把与楼梯相邻的房间误当目标。
                clipped=(max(0,int(box[0])),max(0,int(box[1])),
                         min(frame.width,int(box[2])+1),min(frame.height,int(box[3])+1))
                if mask.crop(clipped).histogram()[255] < .68*mask.histogram()[255]:
                    continue
            root.mkdir(parents=True,exist_ok=True)
            mask_path,cutout_path=root/"mask.png",root/"cutout.png"
            mask.save(mask_path)
            alpha=mask.filter(ImageFilter.GaussianBlur(.55))
            rgba=frame.convert("RGBA")
            rgba.putalpha(alpha)
            rgba.crop(alpha.getbbox()).save(cutout_path)
            metrics["valid"]=True
            info=dict(mask=str(mask_path),cutout=str(cutout_path),label=target,prompt=box if box is not None else list(point),
                      method="Reviewed box → SAM" if manual and box is not None else
                             "Human point → SAM" if manual else "YOLOE target box → SAM",
                      warning="",source_size=list(frame.size),metrics=metrics)
            pending=record.with_suffix(".tmp")
            pending.write_text(json.dumps(info))
            pending.replace(record)
            return {**info,"rank":row["rank"],"image_id":row["image_id"]}
    return None


class ElementIndex:
    def __init__(self):
        # 试点图像证据与人工判定单独保留；不会改写数据集或原有人类评价。
        path=ROOT/"reviewed_evidence.json"
        self.reviewed=json.loads(path.read_text()) if path.exists() else {}
        self.journal=ROOT/"human_confirmations.jsonl"

    def decisions(self):
        if not self.journal.exists():
            return {}
        rows=[json.loads(line) for line in self.journal.read_text().splitlines() if line.strip()]
        return {(r["target"],r["image_id"]):r for r in rows}

    def confirm(self,target,image_id,choice,point=None):
        if choice not in ("Present","Absent","Unclear"):
            raise ValueError("Choose Present, Absent, or Unclear.")
        record=dict(target=target,image_id=image_id,choice=choice,point=point,
                    timestamp_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        with om.LOCK,self.journal.open("a",encoding="utf-8") as stream:
            stream.write(json.dumps(record)+"\n")

    def rank(self,target,films):
        decisions=self.decisions()
        evidence=self.reviewed.get(target,{})
        # 语义前十五与已检查证据都进入候选，未筛选的原排名仍可比较。
        pool=[r for i,r in enumerate(films) if i<15 or r["image_id"] in evidence or (target,r["image_id"]) in decisions]
        result=[]
        for row in pool:
            reviewed=evidence.get(row["image_id"],{})
            human=decisions.get((target,row["image_id"]),{})
            hits=[]
            error=""
            try:
                hits=[h for h in proposals(row) if h["category"]==target]
            except (RuntimeError,ImportError,OSError,ValueError) as exc:
                error=str(exc)
            hits.sort(key=lambda h:-h["confidence"])
            detection=hits[0] if hits else None
            fragment=None
            reviewed_box=reviewed.get("box")
            # 人工否定覆盖试点证据；未确认的模型命中只能是 Uncertain。
            positive=human.get("choice")=="Present" or (not human and reviewed.get("present") is True)
            negative=human.get("choice")=="Absent" or (not human and reviewed.get("present") is False)
            status="Verified" if positive else "Not Detected" if negative else "Uncertain" if hits or error or human else "Not Detected"
            human_point = human.get("point") if human.get("choice")=="Present" else None
            if human_point:
                try:
                    fragment=target_cutout(row,target,point=tuple(human_point),manual=True)
                except (RuntimeError,ImportError,OSError,ValueError) as exc:
                    error=str(exc)
            if status!="Not Detected" and not fragment:
                candidates=([reviewed_box] if positive and reviewed_box else [])+[h["box"] for h in hits[:2]]
                for box in candidates:
                    try:
                        fragment=target_cutout(row,target,box=box,manual=box==reviewed_box)
                    except (RuntimeError,ImportError,OSError,ValueError) as exc:
                        error=str(exc)
                    if fragment:
                        break
            # 对目视确认但尚未确认轮廓的自动候选保留预览，不进入最终构图。
            mask_reviewed=bool(fragment and ((reviewed.get("mask_reviewed") and fragment["prompt"]==reviewed_box)
                                               or (human_point and fragment["prompt"]==human_point)))
            conf=detection["confidence"] if detection else 0.0
            quality=(1-fragment["metrics"]["fill"])*.6 + min(fragment["metrics"]["coverage"]/.08,1)*.4 if fragment else 0
            score=.55*row["score"]+.30*conf+.15*quality
            reason=("Confirmed by user" if human.get("choice") in ("Present","Absent") else
                    reviewed.get("note") if reviewed.get("note") and not human else
                    "Detector proposal; presence not confirmed" if hits else
                    "No target proposal in the screened frame")
            if error:
                reason=f"{reason}. {error}"
            result.append({**row,"target":target,"status":status,"detected_category":detection["label"] if detection else "",
                           "element_score":score,"detector_confidence":conf,"fragment":fragment,
                           "mask_reviewed":mask_reviewed,"reason":reason,
                           "verification_origin":"User" if human else "Assistant visual review" if reviewed else "Model only"})
        result.sort(key=lambda r:({"Verified":0,"Uncertain":1,"Not Detected":2}[r["status"]],-r["element_score"],r["rank"]))
        for index,row in enumerate(result,1):
            row["element_rank"]=index
        return result

    def select(self,candidates,top_only,target_count):
        # 没有经确认的目标轮廓就保持空白，不使用别的构件补齐。
        eligible=[r for r in candidates if r["status"]=="Verified" and r["mask_reviewed"]]
        if top_only:
            eligible=[r for r in eligible if r["element_rank"]<=5]
        return [{**r["fragment"],"element_rank":r["element_rank"],
                 "selection_reason":f"Verified {r['target']} with a reviewed target mask; element rank #{r['element_rank']}.",
                 "element_verification":r["verification_origin"],"detector_confidence":r["detector_confidence"]}
                for r in eligible[:target_count]]
