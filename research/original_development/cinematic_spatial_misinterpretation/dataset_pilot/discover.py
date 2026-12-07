"""用 Commons 官方接口搜索题材；本步骤只取元数据。"""
import json
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parent
COMMONS = "https://commons.wikimedia.org/w/api.php"
WIKI = "https://en.wikipedia.org/w/api.php"
SESSION = requests.Session()
SESSION.headers["User-Agent"] = "FragmentsOfCinema/1.0 (UCL architectural research pilot; local dataset audit)"

def api(url=COMMONS, **params):
    # 对公共接口使用小批次和明确超时。
    r=SESSION.get(url,params={"format":"json","formatversion":2,**params},timeout=25)
    r.raise_for_status()
    data=r.json()
    if "error" in data:
        raise ValueError(data["error"])
    return data["query"]

def main():
    queries={
        "corridors":"corridor museum interior",
        "courtyards":"courtyard architecture cloister",
        "thresholds":"doorway stone arch entrance",
        "staircases":"interior staircase museum",
        "enclosed rooms":"historic interior room museum",
        "fragmented interiors":"ruined interior arches abbey",
        "colonnades":"colonnade columns portico",
        "spatial connections":"covered pedestrian bridge interior",
    }
    data={}
    for category,query in queries.items():
        # 文件命名空间限定为媒体，输出供人工筛选。
        results=api(action="query",list="search",srsearch=f"{query} filetype:bitmap",srnamespace=6,srlimit=10)["search"]
        data[category]=[(r["pageid"],r["title"]) for r in results]
        print(category,data[category],flush=True)
    (ROOT/"discovery.json").write_text(json.dumps(data,ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
