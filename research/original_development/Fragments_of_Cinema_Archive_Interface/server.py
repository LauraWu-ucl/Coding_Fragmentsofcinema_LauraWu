"""独立电影档案服务；原始元数据和图片保持只读，导出单独存放。"""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import tempfile

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent
INDEX = ROOT.parent / "Panoramas_of_Cinema_Archive_Study/data/candidates.jsonl"
DATASET = ROOT.parent / "Panoramas_Cinematic_Images"
MEDIA_INDEX = DATASET / "metadata/images.jsonl"
EXPORTS = ROOT / "exports/selections"
ROWS = [json.loads(line) for line in INDEX.read_text().splitlines() if line.strip()]
BY_ID = {row["record_id"]: row for row in ROWS}
MEDIA = {row["record_id"]: row for row in
         (json.loads(line) for line in MEDIA_INDEX.read_text().splitlines() if line.strip())}
assert len(ROWS) == len(BY_ID) == 400
app = FastAPI(title="Fragments of Cinema Archive")
app.mount("/static", StaticFiles(directory=ROOT/"static"), name="static")

def media_path(record_id):
    # 仅根据受信的现有索引解析图片，拒绝越过数据集根目录的路径。
    value = MEDIA.get(record_id, {}).get("local_image_path")
    if not value:
        return None
    path = (DATASET/value).resolve()
    return path if path.is_relative_to(DATASET.resolve()) and path.is_file() else None

def adapt(row):
    local = MEDIA.get(row["record_id"], {})
    result = {**row}
    for key in ["local_image_path","local_video_path","width","height","sha256","pixel_sha256","status"]:
        if key in local:
            result[key] = local[key]
    path = media_path(row["record_id"])
    # 播放许可必须是来源记录的肯定值；公开链接不自动启用视频。
    playable = row.get("video_url") if row.get("video_playback_permitted") is True else None
    result["media"] = dict(image_available=path is not None,
                          preview_url=f'/media/{row["record_id"]}' if path else None,
                          absolute_image_path=str(path) if path else None,
                          video_preview_url=playable,
                          video_status="available" if playable else
                          "permission_unverified" if row.get("video_url") else "not_recorded")
    return result

def matches_label(row, field, value):
    labels = row.get(field)
    if value == "__unknown":
        return labels is None
    if value == "__known":
        return bool(labels)
    return value in (labels or [])

@app.get("/")
def home():
    return FileResponse(ROOT/"static/index.html")

@app.get("/api/catalog")
def catalog():
    # 可选标签完全来自数据；不把尚未记录的对象或人脸当作已识别标签。
    facets = {}
    for name in ["place","object","people","face"]:
        field = name+"_labels"
        values = Counter(label for row in ROWS for label in row.get(field) or [])
        facets[name] = dict(values=dict(sorted(values.items())),
                            unknown=sum(row.get(field) is None for row in ROWS),
                            known=sum(bool(row.get(field)) for row in ROWS))
    films = dict(sorted({r["film_id"]:r["film_title"] for r in ROWS}.items(),
                        key=lambda item: item[1]))
    return dict(total=len(ROWS),films=films,facets=facets,
                local_images=sum(media_path(row["record_id"]) is not None for row in ROWS),
                scene_index=[dict(record_id=row["record_id"],film_title=row["film_title"],
                                  preview_url=f'/media/{row["record_id"]}' if media_path(row["record_id"]) else None)
                             for row in ROWS])

@app.get("/api/scenes")
def scenes(q: str = "", place: list[str] = Query(default=[]), object: list[str] = Query(default=[]),
           people: list[str] = Query(default=[]), face: list[str] = Query(default=[]),
           film: list[str] = Query(default=[]), page: int = Query(1,ge=1),
           page_size: int = Query(24,ge=1,le=96)):
    terms = q.casefold().split()
    filtered = []
    for row in ROWS:
        searchable = " ".join(str(row.get(key) or "") for key in
                              ["film_title","film_id","source_frame_id","record_id"] )
        searchable += " " + " ".join(label for field in ["place_labels","object_labels","people_labels","face_labels"]
                                    for label in row.get(field) or [])
        if any(term not in searchable.casefold() for term in terms):
            continue
        if film and row["film_id"] not in film:
            continue
        filters = {"place":place,"object":object,"people":people,"face":face}
        if any(values and not any(matches_label(row,name+"_labels",value) for value in values)
               for name,values in filters.items()):
            continue
        filtered.append(row)
    filtered.sort(key=lambda row:(row["film_title"],row["record_id"]))
    pages = max(1,(len(filtered)+page_size-1)//page_size)
    current = min(page,pages)
    start = (current-1)*page_size
    return dict(total=len(filtered),page=current,pages=pages,page_size=page_size,
                records=[adapt(row) for row in filtered[start:start+page_size]])

@app.get("/api/scenes/{record_id}")
def detail(record_id: str):
    if record_id not in BY_ID:
        raise HTTPException(404,"Unknown scene record")
    return adapt(BY_ID[record_id])

@app.get("/media/{record_id}")
def media(record_id: str):
    path = media_path(record_id)
    if not path:
        raise HTTPException(404,"Local image unavailable; use the recorded source link")
    return FileResponse(path,headers={"Cache-Control":"private, max-age=3600"})

class Selection(BaseModel):
    record_ids: list[str] = Field(min_length=1,max_length=400)

@app.post("/api/selections")
def export_selection(selection: Selection):
    identities = list(dict.fromkeys(selection.record_ids))
    if any(identity not in BY_ID for identity in identities):
        raise HTTPException(422,"Selection includes an unknown record ID")
    # 导出原有稳定 record_id；来源未提供的 scene_id 保持 null。
    result = dict(schema_version=1,workflow="Fragments of Cinema Archive → Montage Studio",
                  created_at=datetime.now(timezone.utc).isoformat(),
                  id_field="record_id",selected_scene_ids=identities,selected_record_ids=identities,
                  count=len(identities),source_index=str(INDEX),media_index=str(MEDIA_INDEX),
                  dataset_root=str(DATASET),analysis_outputs=[],
                  scenes=[adapt(BY_ID[identity]) for identity in identities])
    data = json.dumps(result,ensure_ascii=False,indent=2).encode()
    signature = hashlib.sha256(data).hexdigest()[:20]
    filename = "selection-"+signature+".json"
    descriptor, temporary = tempfile.mkstemp(dir=EXPORTS,suffix=".tmp")
    try:
        with os.fdopen(descriptor,"wb") as stream:
            stream.write(data)
        Path(temporary).replace(EXPORTS/filename)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return dict(filename=filename,url="/exports/"+filename,count=len(identities))

@app.get("/exports/{filename}")
def exported(filename: str):
    if not filename.startswith("selection-") or not filename.endswith(".json") or Path(filename).name!=filename:
        raise HTTPException(404)
    path = EXPORTS/filename
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path,filename=filename,media_type="application/json")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app,host="127.0.0.1",port=7879)
