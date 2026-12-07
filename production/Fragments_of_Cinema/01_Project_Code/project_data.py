"""项目统一只读数据入口；由现有 record_id 连接原始媒体与独立分析结果。"""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class ProjectData:
    def __init__(self, config=ROOT/"project_config.json"):
        self.root = Path(config).resolve().parent
        self.config = json.loads(Path(config).read_text())
        if self.config.get("schema_version") != 1:
            raise ValueError("Unsupported registry version")
        dataset = self.config["primary_dataset"]
        self.index = Path(dataset["metadata_index"])
        self.media_root = Path(dataset["media_root"]).resolve()
        self.analysis_root = self.root/self.config["analysis"]["root"]
        self.index_sha256 = hashlib.sha256(self.index.read_bytes()).hexdigest()
        index_rows = [json.loads(line) for line in self.index.read_text().splitlines() if line.strip()]
        self.records = {r["record_id"]:r for r in index_rows}
        if len(index_rows)!=len(self.records):
            raise ValueError("Duplicate source record IDs")
        media_rows = [json.loads(line) for line in Path(dataset["media_index"]).read_text().splitlines() if line.strip()]
        self.media = {r["record_id"]:r for r in media_rows}
        if len(media_rows)!=len(self.media) or len(self.records)!=dataset["expected_records"]:
            raise ValueError("Duplicate or incomplete dataset records")
        if set(self.media)!=set(self.records):
            raise ValueError("Candidate and media IDs differ")
        self.dataset_root = Path(dataset["dataset_root"]).resolve()

    def record(self, record_id, verify_hash=False):
        # 媒体必须通过显式身份、来源 URL 和哈希建立联系，不用片名猜配。
        original = self.records[record_id]
        acquired = self.media[record_id]
        if acquired["image_url"]!=original["image_url"] or acquired["film_id"]!=original["film_id"]:
            raise ValueError("Source identity mismatch: "+record_id)
        path = (self.dataset_root/acquired["local_image_path"]).resolve()
        if not path.is_relative_to(self.media_root) or not path.is_file():
            raise ValueError("Missing or outside-root image: "+record_id)
        if verify_hash and hashlib.sha256(path.read_bytes()).hexdigest()!=acquired["sha256"]:
            raise ValueError("Image hash mismatch: "+record_id)
        return dict(record_id=record_id,scene_id=original.get("scene_id"),metadata=original,
                    media=dict(image_path=str(path),sha256=acquired["sha256"],
                               pixel_sha256=acquired["pixel_sha256"],
                               width=acquired["width"],height=acquired["height"]),
                    analysis_root=str(self.analysis_root))

    def media_manifest(self):
        assets = {}
        for record_id in self.records:
            record = self.record(record_id,verify_hash=True)
            assets[record_id]=dict(image_path=record["media"]["image_path"],
                                  video_path=None,video_url=None,playback_permitted=False,
                                  permission_evidence=None,sha256=record["media"]["sha256"],
                                  provenance=dict(source_image_url=record["metadata"]["image_url"],
                                                  index_sha256=self.index_sha256,
                                                  image_sha256=record["media"]["sha256"],
                                                  intended_use="User-approved local UCL coursework; source rights unverified"))
        return dict(schema_version=1,assets=assets)

    def selection_ids(self, document):
        # A 与 B 都提供稳定 record_id 列表；来源的空 scene_id 不参与连接。
        ids = document.get("selected_record_ids")
        if not isinstance(ids,list) or not ids or any(not isinstance(r,str) or r not in self.records for r in ids):
            raise ValueError("Selection must contain known Panoramas record IDs")
        if document.get("source_sha256") and document["source_sha256"]!=self.index_sha256:
            raise ValueError("Selection refers to a different source index")
        return list(dict.fromkeys(ids))
