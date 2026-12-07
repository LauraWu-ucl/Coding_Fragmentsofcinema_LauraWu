"""验证精选 Commons 文件的许可，然后下载并检查本地试点图像。"""
from hashlib import sha256
from html import unescape
from io import BytesIO
from pathlib import Path
import csv
import json
import re

from PIL import Image
from discover import api, SESSION, ROOT

# 只选不同场所的图片，避免用同一视角的连拍填充额度。
SELECTIONS = {
    "corridors": [59817038, 193817577, 8928433, 158041792],
    "courtyards": [21624542, 53436309, 23468904, 191808256],
    "thresholds": [13524666, 34693186, 13586077, 13385671],
    "staircases": [42991608, 169983722, 142581201, 48300905],
    "enclosed rooms": [179219242, 151150975, 145086816, 77820804],
    "fragmented interiors": [71346308, 17310663, 201448053, 71296123],
    "colonnades": [43855108, 13618037, 14188840, 87748908],
    "spatial connections": [73132929, 47674548, 48876947, 68411768],
}
DATE = "2026-11-17"

def clean(value):
    # Commons 的扩展元数据包含 HTML，显示时只使用纯文本。
    return unescape(re.sub(r"<[^>]*>"," ", re.sub(r"<(?:br|/div)[^>]*>","; ",value))).strip()

def write_rows(path, records):
    if records:
        with path.open("w",newline="",encoding="utf-8-sig") as stream:
            writer=csv.DictWriter(stream,list(records[0]))
            writer.writeheader()
            writer.writerows(records)

def image_info(pageids):
    # 在获取文件像素前保存包含权利字段的原始档案证据。
    return api(action="query",pageids="|".join(map(str,pageids)),prop="imageinfo",
               iiprop="url|extmetadata|sha1|mime|size",iiurlwidth=960)["pages"]

def main():
    dest=ROOT/"references"
    dest.mkdir(exist_ok=True)
    accepted,skipped,failed,evidence=[],[],[],[]
    seen=set()
    for index,(category,ids) in enumerate(SELECTIONS.items()):
        wanted=3 if index<4 else 2
        count=0
        pages={p["pageid"]:p for p in image_info(ids) if "pageid" in p}
        for pid in ids:
            if count==wanted:
                break
            page=pages[pid]
            info=page.get("imageinfo",[{}])[0]
            meta=info.get("extmetadata",{})
            field=lambda key: clean(meta.get(key,{}).get("value",""))
            license_name=field("LicenseShortName")
            url=field("LicenseUrl").replace("http://","https://",1)
            artist=field("Artist")
            restriction=field("Restrictions")
            evidence.append(page)
            # 仅接纳有明确许可链接和署名的图片；额外限制交人工核查。
            if (not license_name.startswith(("CC BY","CC0")) or re.search(r"\b(?:NC|ND)\b",license_name)
                    or not url.startswith("https://creativecommons.org/") or not artist or restriction
                    or info.get("mime") not in {"image/jpeg","image/png"}):
                skipped.append(dict(page_id=pid,title=page["title"],reason=f"Rights or format excluded: {license_name}; {restriction or 'no extra restrictions listed'}"))
                continue
            name=f"commons-{pid}.jpg"
            image_url=info.get("thumburl") or info["url"]
            try:
                r=SESSION.get(image_url,timeout=25)
                r.raise_for_status()
                with Image.open(BytesIO(r.content)) as im:
                    rgb=im.convert("RGB")
                if min(rgb.size)<200:
                    raise ValueError("Image below 200 pixels on shortest side")
                fingerprint=sha256(str(rgb.size).encode()+rgb.tobytes()).hexdigest()
                if fingerprint in seen:
                    raise ValueError("Exact decoded-pixel duplicate")
                seen.add(fingerprint)
                rgb.thumbnail((1150,1150))
                rgb.save(dest/name,quality=93)
            except (OSError,ValueError, __import__("requests").RequestException) as error:
                failed.append(dict(page_id=pid,title=page["title"],image_url=image_url,error=str(error)))
                print("DOWNLOAD FAILED",pid,error,flush=True)
                continue
            count+=1
            accepted.append(dict(image_id=f"commons-{pid}",filename=name,title=page["title"].removeprefix("File:"),
                                 creator=artist,source_page=info["descriptionurl"],source_url=info["url"],
                                 image_url=image_url,license_or_usage_notes=license_name,license_url=url,
                                 attribution=field("Attribution") or artist,verified_on=DATE,spatial_category=category,
                                 changes="Resized and encoded as JPEG for the local pilot",pixel_sha256=fingerprint))
            print(category,pid,license_name,flush=True)
    write_rows(dest/"metadata.csv",accepted)
    (ROOT/"reference_evidence.json").write_text(json.dumps(evidence,ensure_ascii=False,indent=2))
    (ROOT/"collection_log.json").write_text(json.dumps({"accepted":len(accepted),"excluded":skipped,"failed_downloads":failed},ensure_ascii=False,indent=2))
    print("Accepted",len(accepted),"failed downloads",len(failed),flush=True)

if __name__=="__main__":
    main()
