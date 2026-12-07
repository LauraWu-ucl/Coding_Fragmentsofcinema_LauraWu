"""把明确提交的人工评价追加到本地研究记录。"""
import csv
from datetime import datetime, timezone
from fcntl import flock, LOCK_EX

JUDGMENTS = ["Matches", "Partly matches", "Does not match", "Unsure"]
FIELDS = ["query", "image_id", "clip_similarity", "judgment", "timestamp_utc"]

def append_judgment(path, query, record, judgment):
    # 只有有效的人工选项可提交；在锁内写入表头和记录，兼容多个本机进程。
    if judgment not in JUDGMENTS:
        raise ValueError("Unsupported judgment")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="") as file:
        flock(file, LOCK_EX)
        writer = csv.writer(file)
        if file.tell() == 0:
            writer.writerow(FIELDS)
        writer.writerow([query, record["image_id"], record["score"], judgment,
                         datetime.now(timezone.utc).isoformat(timespec="seconds")])
        file.flush()
