"""只读重放项目管线，将审计和新增缓存写入独立目录。"""
import csv
import inspect
import json
from pathlib import Path
import sys
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFilter, ImageOps

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import app
import object_montage as montage

def table(name, rows):
    # 使用统一字段顺序，保留原始分数与来源信息。
    keys = list(dict.fromkeys(k for row in rows for k in row))
    with (HERE/name).open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, keys)
        writer.writeheader()
        writer.writerows(rows)

def traced_composition(fragments, rule):
    # 读取生产构图函数的实际中间值，不另写一套可能有偏差的摆放算法。
    lines, first = inspect.getsourcelines(montage.compose)
    before = first + next(i for i,line in enumerate(lines) if "turn = rng" in line)
    placed = first + next(i for i,line in enumerate(lines) if "canvas.alpha_composite(layer)" in line)
    poses, scale = {}, {}
    def trace(frame,event,_):
        if frame.f_code is not montage.compose.__code__:
            return None
        if event=="line" and frame.f_lineno in (before,placed):
            local=frame.f_locals
            key=local["frag"]["image_id"]
            piece=local["piece"]
            if frame.f_lineno==before:
                with Image.open(local["frag"]["cutout"]) as source:
                    scale[key]=(piece.width/source.width,piece.height/source.height)
            else:
                layer=local["layer"].getchannel("A")
                poses[key]=dict(x_px=local["x"]-piece.width//2,y_px=local["y"]-piece.height,
                                rotated_width_px=piece.width,rotated_height_px=piece.height,
                                scale_x=scale[key][0],scale_y=scale[key][1],rotation_deg=local["turn"],
                                layer_bbox=list(layer.getbbox()),layer_pixels=sum(layer.histogram()[1:]))
        return trace
    previous=sys.gettrace()
    sys.settrace(trace)
    try:
        scene,layers=montage.compose(fragments,42,rule,diagnostics=True)
        return scene,layers,poses
    finally:
        sys.settrace(previous)

def main():
    checkpoint=next(Path.home().glob(".cache/huggingface/hub/models--laion--CLIP-ViT-B-32-laion2B-s34B-b79K/snapshots/*/open_clip_model.safetensors"))
    archive=app.Archive(app.DEFAULT_FILM_DIR,HERE.parent/"references",checkpoint,expand=True)
    cache=HERE/"replay_cache"
    cache.mkdir(exist_ok=True)
    # 现有缓存通过链接读取；未见的结果在审计目录中独立保存。
    for folder in montage.CACHE.iterdir():
        if folder.is_dir() and not (cache/folder.name).exists():
            (cache/folder.name).symlink_to(folder,target_is_directory=True)
    details, attempts, rankings, summary=[],[],[],[]
    gallery=Image.new("RGB",(1200,790),"#231f1c")
    draw=ImageDraw.Draw(gallery)
    queries=("isolation","openness","tension","fragmentation")
    original_extract=montage.extract
    with patch.object(montage,"CACHE",cache):
        for index,query in enumerate(queries):
            word,ranked=archive.rank(query)
            films=ranked["cinema"]
            top=films[:5]
            rankings.extend(dict(query=query,rank=r["rank"],image_id=r["image_id"],filename=r["filename"],
                                 film=r["film_title"],score=r["score"],source=r["source"]) for r in top)
            observed=[]
            def observed_extract(row):
                # 记录每幅尝试帧的最终掩码状态，包括有效但未被组成采用的帧。
                try:
                    fragment=original_extract(row)
                except (ValueError,RuntimeError,OSError,ImportError) as error:
                    observed.append((row,None,str(error)))
                    raise
                observed.append((row,fragment,""))
                return fragment
            with patch.object(montage,"extract",observed_extract):
                fragments,_=montage.choose_fragments(films[:3],films)
            final_ids={f["image_id"] for f in fragments}
            assert len(fragments)>=2
            scene,layers,poses=traced_composition(fragments,word["rule"])
            scene.save(HERE/f"{query}.png")
            if query in ("isolation","openness","tension"):
                # 与已交付的生产构图逐像素核对。
                keys={"isolation":"6afae96e3263","openness":"bd411bed15ad","tension":"0b5f4223f7a9"}
                old=HERE.parent/"outputs/spatial_scene_demos"/query/f"silhouette-{keys[query]}.png"
                with Image.open(old) as known:
                    assert scene.tobytes()==known.tobytes()
            montage.diagnostic_sheet(films,scene,layers).save(HERE/f"{query}-stages.png")
            thumb=ImageOps.contain(scene,(590,354))
            x,y=index%2*600,index//2*395
            gallery.paste(thumb,(x+5,y+32))
            draw.text((x+10,y+7),query.upper(),fill="#e7d4b9",font_size=18)
            by_id={r["image_id"]:r for r in films}
            # 测量蒙版来源、缩放后占地以及其像素边界。
            for order,(fragment,layer) in enumerate(layers,1):
                row=by_id[fragment["image_id"]]
                with Image.open(fragment["mask"]) as mask, Image.open(fragment["cutout"]) as cutout:
                    alpha=mask.filter(ImageFilter.GaussianBlur(.55))
                    src=montage.load_frame(row["path"]).crop(alpha.getbbox())
                    matches=src.tobytes()==cutout.convert("RGB").tobytes()
                    assert matches and montage.mask_metrics(mask)["valid"]
                reason=("Initial window retained" if row["rank"]<=3 else
                        "Later-ranked structure filled an architectural slot unavailable in the initial window"
                        if fragment["label"] in montage.STRUCTURE else "Later-ranked frame filled a remaining slot")
                details.append(dict(query=query,layer_order=order,image_id=row["image_id"],filename=row["filename"],
                                    film_title=row["film_title"],source=row["source"],usage=row["usage"],
                                    rank=row["rank"],clip_similarity=row["score"],in_top_five=row["rank"]<=5,
                                    label=fragment["label"],method=fragment["method"],prompt=fragment["prompt"],
                                    mask_status="accepted",selection_reason=reason,retains_source_rgb=matches,
                                    **fragment["metrics"],**poses[row["image_id"]]))
            for row,frag,error in observed:
                selected=row["image_id"] in final_ids
                attempts.append(dict(query=query,rank=row["rank"],clip_similarity=row["score"],image_id=row["image_id"],
                                     filename=row["filename"],film=row["film_title"],source=row["source"],
                                     status="used" if selected else "valid but not chosen" if frag else "no usable mask",
                                     label=frag["label"] if frag else "",method=frag["method"] if frag else "",
                                     detail=error,**(frag["metrics"] if frag else {})))
            n=sum(f["rank"]<=5 for f in fragments)
            summary.append(dict(query=query,rule=word["rule"],initial_ranks=[r["rank"] for r in films[:3]],
                                final_ranks=[f["rank"] for f in fragments],top_five=n,total=len(fragments),
                                percent_top_five=100*n/len(fragments),frames_attempted=len(observed),
                                top_five_no_usable=sum(r["rank"]<=5 and f is None for r,f,_ in observed),
                                used_point_fallback=sum("point" in f["method"].lower() for f in fragments)))
    table("final_fragments.csv",details)
    table("attempted_sources.csv",attempts)
    table("visible_top_five.csv",rankings)
    table("summary.csv",summary)
    gallery.save(HERE/"query_comparison.jpg",quality=93)
    print(json.dumps(summary,indent=2))

if __name__=="__main__":
    main()
