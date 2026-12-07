"""核查试点数据、三组查找结果及标注导出语义。"""
from collections import Counter
from hashlib import sha256
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sys

from PIL import Image,ImageOps
from discover import ROOT
from collect import write_rows

sys.path.insert(0,str(ROOT.parent))
import app
from dataset_pilot.interface import Pilot


def hashes(path):
    # 解码像素与感知哈希同时核查，不把重复图像当成新的空间样本。
    with Image.open(path) as file:
        rgb=ImageOps.exif_transpose(file).convert("RGB")
        small=rgb.convert("L").resize((9,8),Image.Resampling.LANCZOS)
    key=sha256(str(rgb.size).encode()+rgb.tobytes()).hexdigest()
    perceptual=sum((small.getpixel((x,y))>small.getpixel((x+1,y)))<<(y*8+x)
                   for y in range(8) for x in range(8))
    return key,perceptual


def main():
    checkpoint=next(Path.home().glob(".cache/huggingface/hub/models--laion--CLIP-ViT-B-32-laion2B-s34B-b79K/snapshots/*/open_clip_model.safetensors"))

    class PilotArchive(app.Archive):
        # 参考向量与文本向量都放入独立缓存。
        reference_cache_dir=ROOT/"cache"

    archive=PilotArchive(app.DEFAULT_FILM_DIR,ROOT/"references",checkpoint,expand=True)
    tag=f"{app.MODEL}:{app.TAG}:{app.open_clip.__version__}:{checkpoint}:{checkpoint.stat().st_mtime_ns}"
    pilot=Pilot(archive,app.csv_rows,tag)
    refs=app.csv_rows(ROOT/"references/metadata.csv")
    cinema=app.csv_rows(ROOT/"cinematic_audit.csv")
    counts=Counter(r["dataset"] for r in archive.rows)
    assert counts=={"cinema":50,"reference":20}
    assert len(pilot.texts)==len({r["text_id"] for r in pilot.texts})==20
    assert len({r["description"] for r in pilot.texts})==20
    assert len({r["source_url"] for r in refs})==20
    assert all(r[k] for r in refs for k in ("creator","title","source_page","image_url","license_url","verified_on","attribution"))
    marks=[(r["image_id"],r["dataset"],*hashes(Path(r["path"]))) for r in archive.rows]
    exact,near=[],[]
    for a,b in combinations(marks,2):
        if a[2]==b[2]:
            exact.append([a[0],b[0]])
        elif (a[3]^b[3]).bit_count()<=6:
            near.append([a[0],b[0]])
    assert not exact
    results=[]
    for query in ("open courtyard","monumental staircase","narrow corridor","threshold"):
        _,ranked=archive.rank(query)
        for dataset,items in [*ranked.items(),("text",pilot.rank_text(query))]:
            for rank,r in enumerate(items[:5],1):
                reference=pilot.refs.get(r.get("image_id"),{})
                results.append(dict(query=query,dataset=dataset,rank=rank,
                                    record_id=r.get("image_id",r.get("text_id")),
                                    title=r.get("title") or reference.get("title") or r.get("film_title") or r["filename"],
                                    score=r["score"],source=r.get("source") or r.get("source_url")))
        print(query, [(r["dataset"],r["title"]) for r in results[-15:] if r["rank"]==1],flush=True)
    # 测试待应用、已生成、撤销三种状态，不写入任何人工评价。
    with TemporaryDirectory() as directory:
        path=Path(directory)
        p1,p2=path/"first.json",path/"second.json"
        base=dict(query="open courtyard",query_concept=dict(concept="open courtyard",rule="openness"),
                  selected=[dict(image_id="test")],fragments=[])
        for p in (p1,p2):
            p.write_text(json.dumps(base))
        text=next(r for r in pilot.texts if r["title"]=="Courtyard")
        ref=next(iter(pilot.refs))
        prompt,intent,_=pilot.apply_prompt(text["text_id"],"isolation",None,str(p1))
        assert prompt=="open courtyard"
        before=json.loads(Path(pilot.annotate(str(p1),ref,text["text_id"],intent)).read_text())["dataset_pilot"]
        after=json.loads(Path(pilot.annotate(str(p2),ref,text["text_id"],intent)).read_text())["dataset_pilot"]
        assert before["suggested_prompt_association"] is None
        assert after["suggested_prompt_association"]["text_id"]==text["text_id"]
        assert after["pinned_reference"]["source_page"] and after["active_text_rule"]["rule"]=="openness"
        assert pilot.restore_prompt(prompt,intent)[0]=="isolation"
    write_rows(ROOT/"retrieval_top_five.csv",results)
    summary=dict(counts=counts,text_records=len(pilot.texts),
                 reference_categories=Counter(r["spatial_category"] for r in refs),
                 reference_licenses=Counter(r["license_or_usage_notes"] for r in refs),
                 exact_duplicate_pairs=exact,near_duplicate_flags=near,
                 title_gaps=sum(not r["existing_title"] for r in cinema),
                 evidence_backed_title_candidates=sum(bool(r["suggested_title"]) for r in cinema),
                 text_embedding_shape=list(pilot.vectors.shape),
                 image_embedding_shape=list(archive.image_vectors.shape))
    (ROOT/"validation.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2))
    print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)

if __name__=="__main__":
    main()
