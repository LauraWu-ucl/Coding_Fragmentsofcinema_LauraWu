"""创建有出处的描述，并核对电影题名缺口；不改动任何原档案。"""
import json
from urllib.parse import unquote, urlparse, quote

from discover import api, ROOT, WIKI
from collect import DATE, clean, write_rows
import csv

# 对百科术语的简明改写；设计建议词另列，不是原作者的规则。
TEXT = [
("Hallway","A passage inside a building distributes movement to rooms opening off its sides.","transitional space"),
("Courtyard","Buildings or walls bound an outdoor area while the absence of a roof keeps it open to the sky.","open courtyard"),
("Cloister","A covered walkway surrounds an open court, often separated from it by an arcade.","spatial continuity"),
("Stairs","A sequence of treads and risers connects levels, with landings separating flights where needed.","monumental staircase"),
("Colonnade","Regularly spaced columns form a linear architectural edge and can support a roof or entablature.","repetition"),
("Arcade (architecture)","A series of arches carried by piers or columns sets up repeated openings across a boundary.","repetition"),
("Portico","A roofed approach supported by columns marks an entrance and shelters the transition into a building.","threshold"),
("Vestibule (architecture)","A small entrance space mediates between the exterior and a larger interior.","threshold"),
("Narthex","An entrance zone at the front of a church separates arrival from the main nave.","transitional space"),
("Atrium (architecture)","A central open volume can extend through multiple storeys and organise adjacent spaces.","openness"),
("Nave","A church’s central longitudinal space guides movement toward its main liturgical focus.","spatial continuity"),
("Aisle","A lateral route separated by columns or other divisions runs alongside a main space.","narrow corridor"),
("Alcove (architecture)","A recess set into a larger room creates a smaller, partly enclosed position at its edge.","intimate interior"),
("Room","Walls or partitions separate an interior area and give it a bounded use.","enclosed room"),
("Mezzanine","An intermediate level occupies part of a taller room and keeps a visual relationship to the lower floor.","verticality"),
("Skyway","An elevated enclosed or covered route connects buildings across an intervening gap.","spatial continuity"),
("Footbridge","A dedicated pedestrian span creates a crossing over an obstacle or another circulation route.","transitional space"),
("Enfilade (architecture)","Aligned doorways create a continuous view through successive rooms.","spatial continuity"),
("Ruin","Surviving parts of a former structure can expose breaks in enclosure and sections once concealed by roofs or walls.","fragmentation"),
("Folly","A decorative building may resemble a structure with a practical use even when its principal purpose is ornamental.","distorted perspective"),
]

def descriptions():
    # 固定到实际查询到的百科修订；记录贡献者和适用的许可。
    response=api(WIKI,action="query",prop="revisions|extracts|info",inprop="url",
                 rvprop="ids",exintro=1,explaintext=1,exlimit="max",
                 redirects=1,titles="|".join(r[0] for r in TEXT))
    by_title={p["title"]:p for p in response["pages"] if "revisions" in p}
    redirects={x["from"]:x["to"] for x in response.get("redirects",[])}
    records=[]
    for title,description,concept in TEXT:
        page=by_title[redirects.get(title,title)]
        revision=page["revisions"][0]["revid"]
        assert page.get("extract","").strip()
        records.append(dict(text_id=f"wp-{page['pageid']}",title=title,description=description,
                            author=f"English Wikipedia contributors, {page['title']}",
                            source_url=f"https://en.wikipedia.org/w/index.php?oldid={revision}",
                            license="CC BY-SA 4.0",license_url="https://creativecommons.org/licenses/by-sa/4.0/",
                            changes="Paraphrased for the educational pilot",verified_on=DATE,
                            suggested_concept=concept))
        print(title, page["extract"][:145].replace("\n"," "),flush=True)
    write_rows(ROOT/"spatial_text.csv",records)

# 只在档案说明明确写出作品名称时提出候选；原题名仍保持空白。
TITLE_EVIDENCE = {
    "cinema:frame_0001":"Toofan Singh",
    "cinema:frame_0002":"Moça",
    "cinema:frame_0004":"Debt Valley",
    "cinema:frame_0005":"How a French Nobleman Got a Wife Through the New York Herald Personal Columns",
    "cinema:frame_0007":"En el infierno del Chaco",
    "cinema:frame_0008":"Metropolis",
    "cinema:frame_0009":"Metropolis",
    "cinema:frame_0010":"Quanto è bello lu murire acciso",
    "cinema:frame_0011":"Rescued in Mid Air",
    "cinema:frame_0012":"Rescued in Mid Air",
    "cinema:frame_0013":"Rescued in Mid Air",
    "cinema:frame_0014":"Rescued in Mid Air",
    "cinema:frame_0015":"Wider Willen",
    "cinema:frame_0016":"Chinta",
    "cinema:frame_0018":"Minin and Pozharsky",
    "cinema:frame_0019":"Коллежский регистратор",
    "cinema:frame_0020":"Sita Sings the Blues",
    "cinema:frame_0021":"A Car-Tune Portrait",
    "cinema:frame_0022":"Alice Gets Stung",
    "cinema:frame_0024":"Pest Pupil",
    "cinema:frame_0025":"Barmaley",
    "cinema:simple:frame_0030":"Caminandes: Llamigos",
}


def cinema():
    # 只做证据旁表；不把文件名猜测写入原有 film_title。
    with (ROOT.parent/"archive_expansion/active_inventory.csv").open(encoding="utf-8-sig") as stream:
        rows=list(csv.DictReader(stream))
    titles={}
    for row in rows:
        url=urlparse(row["source"])
        tail=unquote(url.path).rsplit("/",1)[-1]
        if not row["film_title"] and url.netloc=="commons.wikimedia.org" and tail.startswith("File:"):
            titles[row["image_id"]]=tail
    lookup={}
    for index in range(0,len(titles),8):
        batch=list(titles.values())[index:index+8]
        try:
            pages=api(action="query",titles="|".join(batch),prop="imageinfo",iiprop="extmetadata|url",
                      redirects=1)["pages"]
            for page in pages:
                lookup[page["title"].replace("_"," ")]=page.get("imageinfo",[{}])[0].get("extmetadata",{})
        except Exception as error:
            print("Cinema evidence request failed:",error,flush=True)
    audit=[]
    for row in rows:
        title=titles.get(row["image_id"],"")
        meta=lookup.get(title.replace("_"," "),{})
        desc=clean(meta.get("ImageDescription",{}).get("value",""))[:900]
        license_name=clean(meta.get("LicenseShortName",{}).get("value",""))
        status="existing title retained" if row["film_title"] else ("source evidence reviewed; see note" if meta else "source unavailable or not structured; manual review")
        audit.append(dict(image_id=row["image_id"],filename=row["filename"],existing_title=row["film_title"],
                          source_url=row["source"],source_file=title,source_description=desc,
                          original_rights_note=row["usage"],api_rights_label=license_name,
                          title_status=status,suggested_title=TITLE_EVIDENCE.get(row["image_id"],"") if desc else "",
                          evidence_note=("Title in Commons description; editorial review before promotion"
                                         if row["image_id"] in TITLE_EVIDENCE and desc else
                                         ("Description does not establish an unambiguous title" if not row["film_title"] else "")),
                          rights_status="Course-only per existing note; do not redistribute" if "FilmGrab" in row["usage"]
                          else "Check underlying film rights; file-level label alone is insufficient",
                          verified_on=DATE))
    write_rows(ROOT/"cinematic_audit.csv",audit)

if __name__=="__main__":
    descriptions()
    cinema()
