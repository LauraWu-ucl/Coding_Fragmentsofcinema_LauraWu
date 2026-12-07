"""将已观察的公开元数据整理为独立候选索引，不下载任何电影媒体。"""
import csv
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence"
DATA = ROOT / "data"
OBSERVED_DATE = "2026-11-18"

def save_csv(path, rows, fields):
    # 数组与对象在 CSV 中保持 JSON 编码，未知值保持空白。
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: json.dumps(row.get(key), ensure_ascii=False)
                             if isinstance(row.get(key), (dict, list)) else row.get(key)
                             for key in fields})

def build():
    raw = json.loads((EVIDENCE / "browser_records.json").read_text())
    clips = {}
    for path in sorted(EVIDENCE.glob("clip_association*.json")):
        item = json.loads(path.read_text())
        clips[item["image_url"]] = item
    records = []
    seen = set()
    for item in raw:
        key = (item["film_id"], item["source_frame_id"])
        if key in seen:
            raise ValueError("Duplicate source identity: " + str(key))
        seen.add(key)
        image = urlsplit(item["image_url"])
        assert image.scheme == "https"
        assert image.hostname == "panoramas-of-cinema.s3.eu-central-1.amazonaws.com"
        assert unquote(image.path).endswith("/" + item["film_id"] + "/by_scene/" + item["source_frame_id"])
        assert re.fullmatch(r"frame-\d+\.jpg", item["source_frame_id"])
        assert item["film_title"].strip()
        clip = clips.get(item["image_url"], {})
        # 不能把帧编号换算为时间，也不能从 by_scene 路径推断独立场景编号。
        records.append(dict(
            record_id="poc:" + sha256("|".join(key).encode()).hexdigest()[:24],
            record_type="candidate_frame",
            provider="Panoramas of Cinema",
            film_id=item["film_id"],
            film_title=item["film_title"],
            title_evidence=item.get("title_evidence", "Provider preview modal"),
            source_url=item["source_url"],
            scene_id=None,
            source_frame_id=item["source_frame_id"],
            place_labels=[item["matched_place"]],
            place_label_evidence="Returned under this place filter; no individual score or visual confirmation",
            object_labels=None,
            face_labels=None,
            people_labels=None,
            image_url=item["image_url"],
            video_url=clip.get("video_url") or None,
            video_duration_seconds=clip.get("video_duration"),
            video_link_evidence="Observed provider player" if clip.get("video_url") else None,
            scene_timestamp_seconds=None,
            local_image_path=None,
            local_video_path=None,
            collection_query=item["collection_query"],
            display_rank=item["display_rank"],
            observed_on=OBSERVED_DATE,
            rights_status="unverified",
            license=None,
            rights_evidence_url=None,
            metadata_extraction_permission="not_documented_in_inspected_pages",
            media_download_permitted=None,
            media_processing_permitted=None,
            media_redistribution_permitted=None,
            visual_label_review="not_performed",
            missing_fields=["scene_id", "object_labels", "face_labels", "people_labels",
                            "scene_timestamp_seconds", "license"]
                           + ([] if clip.get("video_url") else ["video_url"])
        ))
    DATA.mkdir(exist_ok=True)
    (DATA / "candidates.jsonl").write_text(
        "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records))
    save_csv(DATA / "candidates.csv", records, list(records[0]))
    taxonomy = json.loads((EVIDENCE / "taxonomy.json").read_text())
    vocabulary = []
    for category, values in taxonomy.items():
        unique = {}
        for value in values:
            if value["value"] != "0":
                unique[value["value"]] = value["label"]
        vocabulary.extend(dict(category=category, value=value, display_label=label,
                               source_url="https://panoramasofcinema.ch/", observed_on=OBSERVED_DATE)
                          for value, label in sorted(unique.items()))
    save_csv(DATA / "filter_vocabulary.csv", vocabulary,
             ["category", "value", "display_label", "source_url", "observed_on"])
    # 写入新数据库后原子替换，便于重复整理而不留下部分数据库。
    temporary = DATA / "archive.sqlite.tmp"
    if temporary.exists():
        temporary.unlink()
    with sqlite3.connect(temporary) as db:
        db.executescript("""
            PRAGMA foreign_keys=ON;
            CREATE TABLE films(film_id TEXT PRIMARY KEY, film_title TEXT NOT NULL);
            CREATE TABLE candidates(
                record_id TEXT PRIMARY KEY, film_id TEXT NOT NULL REFERENCES films,
                source_frame_id TEXT NOT NULL, source_url TEXT NOT NULL,
                image_url TEXT NOT NULL UNIQUE, video_url TEXT,
                rights_status TEXT NOT NULL, metadata_json TEXT NOT NULL,
                UNIQUE(film_id, source_frame_id)
            );
            CREATE TABLE labels(
                record_id TEXT NOT NULL REFERENCES candidates,
                category TEXT NOT NULL CHECK(category IN ('place','object','face','people')),
                label TEXT NOT NULL, evidence TEXT NOT NULL,
                PRIMARY KEY(record_id, category, label)
            );
            CREATE INDEX label_lookup ON labels(category, label, record_id);
            CREATE VIRTUAL TABLE search_fts USING fts5(record_id UNINDEXED, film_title, film_id, places);
        """)
        for row in records:
            db.execute("INSERT OR IGNORE INTO films VALUES(?,?)", (row["film_id"], row["film_title"]))
            db.execute("INSERT INTO candidates VALUES(?,?,?,?,?,?,?,?)",
                       (row["record_id"], row["film_id"], row["source_frame_id"], row["source_url"],
                        row["image_url"], row["video_url"], row["rights_status"], json.dumps(row, ensure_ascii=False)))
            for category in ("place", "object", "face", "people"):
                for label in row[category + "_labels"] or []:
                    db.execute("INSERT INTO labels VALUES(?,?,?,?)",
                               (row["record_id"], category, label, row.get(category + "_label_evidence", "")))
            db.execute("INSERT INTO search_fts VALUES(?,?,?,?)",
                       (row["record_id"], row["film_title"], row["film_id"], " ".join(row["place_labels"])))
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    temporary.replace(DATA / "archive.sqlite")
    counts = Counter(row["place_labels"][0] for row in records)
    films = Counter(row["film_id"] for row in records)
    quality = dict(
        observed_on=OBSERVED_DATE, records=len(records), distinct_provider_film_ids=len(films),
        distinct_frame_identities=len(seen), distinct_image_urls=len({r["image_url"] for r in records}),
        identity_duplicates=0, url_duplicates=0, image_files_downloaded=0, video_files_downloaded=0,
        known_video_urls=sum(bool(r["video_url"]) for r in records),
        reviewed_visual_labels=0, verified_reuse_permissions=0,
        per_query=dict(sorted(counts.items())), most_repeated_provider_ids=films.most_common(10),
        missing_field_counts={field: sum(r[field] is None for r in records) for field in
                              ["scene_id","object_labels","face_labels","people_labels","scene_timestamp_seconds",
                               "video_url","license","local_image_path","local_video_path"]},
        validation_scope="Source identities, observed titles, URL consistency and local index integrity; media bytes were not downloaded or validated",
        target_status="400 candidate frame references; independent scene boundaries and reusable media remain unverified"
    )
    (DATA / "quality.json").write_text(json.dumps(quality, ensure_ascii=False, indent=2))
    print(json.dumps(quality, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    build()
