"""验证下载图片，更新完整元数据、失败日志、联系表和质量报告。"""
from collections import Counter
import csv
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT.parent / "Panoramas_of_Cinema_Archive_Study/data/candidates.jsonl"
spec = importlib.util.spec_from_file_location("collector", Path(__file__).with_name("collect_images.py"))
collector = importlib.util.module_from_spec(spec)
spec.loader.exec_module(collector)

def csv_write(path, rows, fields):
    # 结构化字段保留 JSON，避免把未知标签转换为“没有对象”。
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict))
                             else value for key, value in row.items()})

def font(size):
    for path in [Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
                 Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")]:
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()

def shortened(draw, text, selected_font, width):
    text = str(text)
    while draw.textlength(text, font=selected_font) > width and len(text) > 1:
        text = text[:-2]
    return text

def main():
    rows = [json.loads(line) for line in INDEX.read_text().splitlines() if line.strip()]
    state_file = ROOT / "logs/download_state.json"
    state = json.loads(state_file.read_text()) if state_file.exists() else {}
    validated = {}
    invalid = {}
    for item in state.values():
        relative = item.get("local_image_path")
        if item["status"] not in {"downloaded", "duplicate"} or relative in validated or relative in invalid:
            continue
        try:
            details = collector.inspect_image((ROOT/relative).read_bytes())
            if details["sha256"] != item["sha256"]:
                raise ValueError("Stored hash does not match image bytes")
            validated[relative] = details
        except (OSError, ValueError) as error:
            invalid[relative] = str(error)
    updated = []
    for row in rows:
        item = state.get(row["record_id"], {"status": "not_attempted"})
        record = {**row, **item, "intended_use": "User-approved local non-commercial UCL coursework",
                  "usage_approval_record": "Explicit user approval in Codex chat on 2026-11-18",
                  "source_license_verified": False, "rights_status": row["rights_status"]}
        if item.get("local_image_path") in invalid:
            record.update(status="invalid", error=invalid[item["local_image_path"]])
        updated.append(record)
    successful = [row for row in updated if row["status"] in {"downloaded", "duplicate"}]
    failures = [row for row in updated if row["status"] not in {"downloaded", "duplicate"}]
    unique = {}
    for row in successful:
        unique.setdefault(row["local_image_path"], row)
    sheets, positions = [], []
    small, title_font = font(13), font(19)
    # 联系表是预览副本，原始下载文件不缩放、不重编码。
    unique_rows = list(unique.values())
    for offset in range(0, len(unique_rows), 40):
        batch = unique_rows[offset:offset+40]
        sheet = Image.new("RGB", (1360, 70+((len(batch)+4)//5)*215), "#171717")
        draw = ImageDraw.Draw(sheet)
        page = offset//40+1
        draw.text((18,16), f"FRAGMENTS OF CINEMA · {offset+1}–{offset+len(batch)} / {len(unique_rows)}",
                  fill="#f1eee8", font=title_font)
        for index, row in enumerate(batch):
            x, y = 18+(index%5)*269, 60+(index//5)*215
            with Image.open(ROOT/row["local_image_path"]) as raw:
                preview = ImageOps.exif_transpose(raw).convert("RGB")
                preview.thumbnail((254,156), Image.Resampling.LANCZOS)
                sheet.paste(preview,(x+(254-preview.width)//2,y+(156-preview.height)//2))
            draw.text((x,y+161),shortened(draw,row["film_title"],small,254),fill="#f1eee8",font=small)
            draw.text((x,y+178),shortened(draw,row["source_frame_id"]+" · "+"/".join(row["place_labels"]),small,254),
                      fill="#c5a47e",font=small)
            draw.text((x,y+195),f'{row["width"]} × {row["height"]} · {row["record_id"][-10:]}',
                      fill="#adadad",font=small)
            positions.append(dict(sheet=f"contact_sheets/contact_{page:02d}.jpg",
                                  record_id=row["record_id"],local_image_path=row["local_image_path"],
                                  x=x,y=y,tile_width=254,tile_height=213))
        relative = f"contact_sheets/contact_{page:02d}.jpg"
        sheet.save(ROOT/relative,quality=90)
        sheets.append(relative)
    (ROOT/"metadata/images.jsonl").write_text(
        "".join(json.dumps(row,ensure_ascii=False)+"\n" for row in updated))
    fields = list(dict.fromkeys(key for row in updated for key in row))
    csv_write(ROOT/"metadata/images.csv",updated,fields)
    csv_write(ROOT/"logs/failures.csv",failures,
              ["record_id","film_id","image_url","status","http_status","error"])
    collector.save_json(ROOT/"logs/failures.json",failures)
    collector.save_json(ROOT/"metadata/contact_sheet_index.json",positions)
    csv_write(ROOT/"metadata/resolution_distribution.csv",
              [dict(width=w,height=h,images=count) for (w,h),count in
               sorted(Counter((d["width"],d["height"]) for d in validated.values()).items())],
              ["width","height","images"])
    quality = dict(
        generated_at=datetime.now(timezone.utc).isoformat(),candidate_records=len(rows),
        successful_image_records=len(successful),unique_image_files=len(unique),
        duplicate_image_records=sum(r["status"]=="duplicate" for r in updated),
        unique_provider_film_ids=len({r["film_id"] for r in successful}),
        failed_or_unavailable_records=len(failures),invalid_images=invalid,
        resolutions={str(w)+"x"+str(h):count for (w,h),count in
                     sorted(Counter((d["width"],d["height"]) for d in validated.values()).items())},
        per_place_query=dict(Counter(r["place_labels"][0] for r in successful)),
        total_image_bytes=sum(d["byte_count"] for d in validated.values()),
        missing_metadata={field:sum(r.get(field) is None for r in successful)
                          for field in ["scene_id","scene_timestamp_seconds","object_labels",
                                        "face_labels","people_labels","video_url","license"]},
        source_bytes_preserved=True,source_licenses_verified=0,videos_downloaded=0,
        contact_sheets=sheets)
    collector.save_json(ROOT/"metadata/validation_report.json",quality)
    report = "# Cinematic image dataset validation\n\n"
    report += f"Candidate records {len(rows)}. Successfully acquired image records {len(successful)}. "
    report += f"Unique physical image files {len(unique)}. Provider film IDs represented {quality['unique_provider_film_ids']}. "
    report += f"Failed or unavailable records {len(failures)}. Exact-pixel duplicate records {quality['duplicate_image_records']}.\n\n"
    report += "All included files passed signature-based format inspection, full image decoding and SHA256 checks. "
    report += "Original response bytes and native dimensions are preserved. Duplicate pixel content shares one canonical local file. "
    report += "Near-duplicate visual scenes are retained. No new inference or architectural analysis was performed.\n\n"
    report += "| Native resolution | Unique files |\n| --- | --- |\n"
    report += "".join(f"| {key} | {value} |\n" for key,value in quality["resolutions"].items())
    report += "\nProvider film IDs can include episodes or multipart works. The local filename uses the stable existing candidate record ID. "
    report += "Provider scene IDs and source-film timestamps remain unknown. Query-derived place labels retain their original evidence.\n\n"
    report += "Downloads were explicitly approved by the user for local non-commercial UCL coursework. "
    report += "The source has not supplied a verified reuse license in the inspected pages. "
    report += "The source rights status remains unverified, and user approval is recorded separately. Videos remain source links.\n\n"
    report += "See metadata/images.csv for each source and local file, logs/attempts.jsonl for request outcomes, "
    report += "logs/failures.csv for unresolved records and metadata/contact_sheet_index.json for preview tile identities.\n"
    (ROOT/"VALIDATION_REPORT.md").write_text(report)
    print(json.dumps(quality,ensure_ascii=False,indent=2))

if __name__ == "__main__":
    main()
