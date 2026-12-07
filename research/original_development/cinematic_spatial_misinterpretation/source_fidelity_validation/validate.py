"""验证来源筛选、剪影覆盖率与共享空间图，并输出四组对照。"""
import csv
import json
from pathlib import Path
import sys

from PIL import Image, ImageChops, ImageDraw, ImageOps

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import app
from object_montage import choose_fragments, compose, extract
from spatial_representation import graph_geometry

def coverage(paths_or_layers):
    # 合并实际透明轮廓，避免重复计算重叠区域；阈值为 50% alpha。
    union=Image.new("L",(2400,1440))
    for item in paths_or_layers:
        if isinstance(item,Image.Image):
            alpha=item.getchannel("A")
        else:
            with Image.open(item) as image:
                alpha=image.getchannel("A")
        union=ImageChops.lighter(union,alpha)
    return sum(union.histogram()[128:])/(2400*1440)

def main():
    checkpoint=next(Path.home().glob(".cache/huggingface/hub/models--laion--CLIP-ViT-B-32-laion2B-s34B-b79K/snapshots/*/open_clip_model.safetensors"))
    archive=app.Archive(app.DEFAULT_FILM_DIR,HERE.parent/"references",checkpoint,expand=True)
    audited=list(csv.DictReader((HERE.parent/"source_montage_audit/final_fragments.csv").open(encoding="utf-8-sig")))
    rows=[]
    sheet=Image.new("RGB",(1320,1616),"#25211d")
    draw=ImageDraw.Draw(sheet)
    sets={"before":{},"after":{}}
    for i,query in enumerate(("isolation","openness","tension","fragmentation")):
        output=HERE/query
        ranking=archive.rank(query)
        films=ranking[1]["cinema"]
        files,selected=app.render(query,0,42,ranking,output)
        fragments,_,_,_=app.segment_selected(files,selected,films,target=5)
        data=json.loads(Path(files[3]).read_text())
        graph=data["spatial_graph"]
        # 二维图层与三维地板共享相同身份、坐标、尺寸和邻接图。
        ids=[n["fragment_id"] for n in graph["nodes"]]
        assert ids==[f["fragment_id"] for f in data["fragments"]]==[r["fragment_id"] for r in data["rooms"]]
        assert graph_geometry(graph)==(data["rooms"],data["boxes"])
        obj=Path(files[2]).read_text()
        assert all(fid in obj for fid in ids)
        assert len(graph["edges"])==len(ids)-1
        # 旧版以实测图层计算等价的并集覆盖率，并核对审计图像。
        old_records=[r for r in audited if r["query"]==query]
        by_id={r["image_id"]:r for r in films}
        old_fragments=[extract(by_id[r["image_id"]]) for r in old_records]
        old,old_layers=compose(old_fragments,42,ranking[0]["rule"],diagnostics=True)
        with Image.open(HERE.parent/"source_montage_audit"/f"{query}.png") as audited_image:
            assert old.tobytes()==audited_image.tobytes()
        strict,_=choose_fragments(selected,films,top_only=True,target=5)
        assert strict and all(f["rank"]<=5 for f in strict)
        if query=="isolation":
            eight,_=choose_fragments(selected,films,include_people=False,target=8)
            assert len(eight)==8 and all(f["label"]!="person" for f in eight)
        for version,a in (("before",old_records),("after",data["fragments"])):
            sets[version][query]={r["image_id"] for r in a}
            n=sum(int(r["rank"])<=5 for r in a)
            rows.append(dict(query=query,version=version,ranks=" ".join(str(r["rank"]) for r in a),
                             top_five=n,accepted=len(a),top_five_pct=round(n/len(a)*100,2),
                             coverage_pct=round(100*coverage([layer for _,layer in old_layers] if version=="before"
                                               else [r["layer"] for r in a]),2),
                             unique_sources=len(sets[version][query]),
                             detected_categories=len({r["label"] for r in a}),
                             named_films=len({by_id[r["image_id"]]["film_title"] for r in a
                                              if by_id[r["image_id"]]["film_title"]}),
                             shared_2d_3d=version=="after",strict_top_five_count=len(strict) if version=="after" else ""))
        with Image.open(files[0]) as current:
            for column,(label,image) in enumerate((("BEFORE",old),("AFTER",current))):
                x,y=column*660,i*404
                draw.text((x+14,y+8),f"{query.upper()} / {label}",fill="#eadcc5",font_size=18)
                sheet.paste(ImageOps.contain(image.convert("RGB"),(638,367)),(x+11,y+34))
        print(query,rows[-2:],flush=True)
    with (HERE/"metrics.csv").open("w",newline="",encoding="utf-8-sig") as handle:
        writer=csv.DictWriter(handle,list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    diversity={k:{"distinct_sources_all_queries":len(set().union(*v.values())),
                  "openness_tension_shared":len(v["openness"]&v["tension"])}
               for k,v in sets.items()}
    (HERE/"diversity.json").write_text(json.dumps(diversity,indent=2)+"\n")
    sheet.save(HERE/"before-after.jpg",quality=93)

if __name__=="__main__":
    main()
