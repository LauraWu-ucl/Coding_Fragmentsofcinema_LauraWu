"""限速采集已有图片索引；默认仅检查本地计划，显式 --download 才发出请求。"""
import argparse
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import hashlib
from io import BytesIO
import json
from pathlib import Path
import ssl
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT.parent / "Panoramas_of_Cinema_Archive_Study/data/candidates.jsonl"
HOST = "panoramas-of-cinema.s3.eu-central-1.amazonaws.com"
MAX_BYTES = 24 * 1024 * 1024
FORMATS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp", "TIFF": ".tif"}

def utc():
    return datetime.now(timezone.utc).isoformat()

def save_json(path, data):
    # 原子替换状态文件，支持中断后续传。
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    temporary.replace(path)

class RestrictedRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, newurl):
        target = urlsplit(newurl)
        if target.scheme != "https" or target.hostname != HOST:
            raise ValueError("Redirect outside the indexed HTTPS host")
        return super().redirect_request(request, fp, code, message, headers, newurl)

def inspect_image(data):
    if not data or len(data) > MAX_BYTES:
        raise ValueError("Empty or oversized image")
    with Image.open(BytesIO(data)) as image:
        image.verify()
    with Image.open(BytesIO(data)) as image:
        image.load()
        if image.format not in FORMATS or min(image.size) < 64:
            raise ValueError("Unsupported format or unusably small image")
        displayed = ImageOps.exif_transpose(image).convert("RGBA")
        return dict(width=image.width, height=image.height, format=image.format,
                    display_width=displayed.width, display_height=displayed.height,
                    byte_count=len(data), sha256=hashlib.sha256(data).hexdigest(),
                    pixel_sha256=hashlib.sha256(str(displayed.size).encode()+displayed.tobytes()).hexdigest())

def wait_seconds(headers):
    value = headers.get("Retry-After", "")
    try:
        return max(0.0, float(value))
    except ValueError:
        try:
            return max(0.0, (parsedate_to_datetime(value)-datetime.now(timezone.utc)).total_seconds())
        except (ValueError, TypeError):
            return 0.0

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, default=INDEX)
    parser.add_argument("--interval", type=float, default=1.0)
    parser.add_argument("--download", action="store_true",
                        help="Explicitly run the approved local image acquisition.")
    args = parser.parse_args()
    if args.interval < .5:
        parser.error("interval must be at least 0.5 seconds")
    rows = [json.loads(line) for line in args.index.read_text().splitlines() if line.strip()]
    assert len({r["record_id"] for r in rows}) == len(rows)
    for row in rows:
        target = urlsplit(row["image_url"])
        assert target.scheme == "https" and target.hostname == HOST
    if not args.download:
        print(json.dumps({"plan_records": len(rows), "network_requests": 0,
                          "rights_status": "unverified", "action": "dry_run"}))
        return
    context = ssl.create_default_context()
    try:
        import certifi
        context = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        pass
    opener = build_opener(RestrictedRedirect(), HTTPSHandler(context=context))
    state_path = ROOT / "logs/download_state.json"
    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    canonical = {}
    # 本地文件重新解码、核对哈希后才算作可跳过的完成记录。
    for record_id, item in list(state.items()):
        if item["status"] not in {"downloaded", "duplicate"}:
            continue
        try:
            details = inspect_image((ROOT/item["local_image_path"]).read_bytes())
            assert details["sha256"] == item["sha256"]
            canonical[details["pixel_sha256"]] = (item["local_image_path"], item["canonical_record_id"])
        except (OSError, ValueError, AssertionError):
            state.pop(record_id)
    last_request = 0.0
    for position, row in enumerate(rows, 1):
        record_id = row["record_id"]
        if state.get(record_id, {}).get("status") in {"downloaded", "duplicate"}:
            continue
        parsed = urlsplit(row["image_url"])
        url = urlunsplit((parsed.scheme, parsed.netloc, quote(parsed.path, safe="/%:@!$&'()*+,;=-._~"),
                         parsed.query, ""))
        stop = False
        for attempt in range(1, 4):
            time.sleep(max(0, args.interval-(time.monotonic()-last_request)))
            last_request = time.monotonic()
            event = dict(record_id=record_id, image_url=row["image_url"], attempt=attempt,
                         time_utc=utc(), http_status=None, error=None)
            item = dict(status="failed", error=None)
            retry = False
            try:
                request = Request(url, headers={
                    "User-Agent": "FragmentsOfCinema-Coursework/1.0 (single-client local academic study)",
                    "Accept": "image/*"})
                with opener.open(request, timeout=25) as response:
                    event["http_status"] = response.status
                    mime = response.headers.get("Content-Type", "")
                    # 对 octet-stream 响应使用实际图片解码验证，不信任后缀。
                    if not (mime.startswith("image/") or mime.split(";")[0] in
                            {"binary/octet-stream", "application/octet-stream"}):
                        raise ValueError("Non-image response " + mime)
                    if int(response.headers.get("Content-Length", "0")) > MAX_BYTES:
                        raise ValueError("Response exceeds byte limit")
                    data = response.read(MAX_BYTES+1)
                    headers = dict(response.headers)
                    final_url = response.geturl()
                details = inspect_image(data)
                match = canonical.get(details["pixel_sha256"])
                if match:
                    relative, canonical_id = match
                    item = dict(status="duplicate", local_image_path=relative,
                                canonical_record_id=canonical_id, duplicate_of=canonical_id,
                                **inspect_image((ROOT/relative).read_bytes()))
                else:
                    relative = "images/"+record_id.replace(":", "_")+FORMATS[details["format"]]
                    temporary = ROOT/(relative+".part")
                    temporary.write_bytes(data)
                    temporary.replace(ROOT/relative)
                    canonical[details["pixel_sha256"]] = (relative, record_id)
                    item = dict(status="downloaded", local_image_path=relative,
                                canonical_record_id=record_id, duplicate_of=None, **details)
                item.update(source_sha256=details["sha256"], final_url=final_url,
                            content_type=mime, downloaded_at=utc(), response_headers=headers)
            except HTTPError as error:
                event.update(http_status=error.code, error=str(error))
                item.update(error=str(error), http_status=error.code)
                # 认证、访问拒绝或限流时停止整批，不尝试规避。
                stop = error.code in {401, 403, 429}
                retry = error.code in {408, 500, 502, 503, 504} and attempt < 3
                delay = max(2**attempt, wait_seconds(error.headers))
                if retry and delay > 60:
                    stop = True
                    item["error"] += "; retry deferred because Retry-After exceeds 60 seconds"
                elif retry:
                    time.sleep(delay)
            except (URLError, OSError, ValueError) as error:
                event["error"] = str(error)
                item["error"] = str(error)
                retry = attempt < 3
                if retry:
                    time.sleep(2**attempt)
            with (ROOT/"logs/attempts.jsonl").open("a") as stream:
                stream.write(json.dumps(event)+"\n")
            if item["status"] != "failed" or stop or not retry:
                break
        state[record_id] = {**item, "record_id": record_id, "image_url": row["image_url"]}
        save_json(state_path, state)
        if position % 20 == 0 or item["status"] == "failed":
            print(json.dumps({"position": position, "downloaded": sum(r["status"]=="downloaded" for r in state.values()),
                              "duplicates": sum(r["status"]=="duplicate" for r in state.values()),
                              "failed": sum(r["status"]=="failed" for r in state.values())}), flush=True)
        if stop:
            print("Stopped on access or rate-limit response; check conditions before resuming.", flush=True)
            break
    print("Acquisition finished; run scripts/prepare_dataset.py to rebuild metadata and previews.", flush=True)

if __name__ == "__main__":
    main()
