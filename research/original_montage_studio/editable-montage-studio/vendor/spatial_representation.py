"""用可审计的中间图描述影片剪影及其设计关系。"""
from hashlib import sha256
from math import atan2, cos, hypot, radians, sin
import random

from PIL import Image


def build_spatial_graph(fragments, seed, rule, distance):
    # 参考剪影的包围盒和类型安排深度；坐标与连接仍是人工设计。
    settings = {
        "isolation": (0.28, 0.86, 0.12),
        "openness": (0.23, 0.78, 0.25),
        "tension": (0.15, 0.91, 0.08),
        "fragmentation": (0.32, 0.86, 0.13),
    }
    spread, near, opening = settings.get(rule,(0.24,0.82,0.15))
    shift = distance/100
    spread *= 1+0.18*shift
    opening *= 1-0.30*shift
    rng = random.Random(seed)
    items = []
    for fragment in fragments:
        with Image.open(fragment["cutout"]) as image:
            width,height = image.size
        items.append((fragment,width,height,width/height))
    # 横向构件更靠后，竖向构件沿两侧形成界面，人物最后作为尺度参照。
    items.sort(key=lambda item:(item[0]["label"]=="person",-item[3],item[0]["rank"]))
    nodes=[]
    for i,(frag,width,height,aspect) in enumerate(items):
        person=frag["label"]=="person"
        horizontal=aspect>1.45
        depth=0.24+(near-0.24)*i/max(1,len(items)-1)
        side = -1 if i%2 else 1
        drift = spread*(0.52+0.45*depth)
        x=0.50 if person else 0.50+side*drift*(0.58 if horizontal else 1.0)
        if rule=="fragmentation" and not person:
            x += side*0.035
        x += rng.uniform(-0.012,0.012)
        angle = (side*(6+8*depth) if rule=="fragmentation" else side*(1.8 if rule=="tension" else 0.6))
        # 宽高受真实剪影比例约束；像素用于比例参考，不用于估计真实米制尺寸。
        max_w = 0.10 if person else (0.52 if horizontal else 0.34)
        max_h = 0.18 if person else (0.38 if horizontal else 0.50)
        factor=min(max_w*2400/width,max_h*1440/height)*(0.70+0.36*depth)
        identity=sha256((frag["image_id"]+"|"+str(frag["prompt"])).encode()).hexdigest()[:14]
        nodes.append({
            "fragment_id":identity,"image_id":frag["image_id"],"category":frag["label"],
            "rank":frag["rank"],"xy":[x,depth],"scale":[width*factor/2400,height*factor/1440],
            "rotation_deg":angle,"source_aspect":aspect,"is_scale_figure":person,
        })
    edges=[{"from":a["fragment_id"],"to":b["fragment_id"],"kind":"passage",
            "width":opening,"interrupted":rule in {"isolation","fragmentation"} and i%2==0}
           for i,(a,b) in enumerate(zip(nodes,nodes[1:]))]
    return {"version":1,"rule":rule,"distance":distance,"seed":seed,
            "parameters":{"spread":spread,"opening":opening,"enclosure":1+0.20*shift},
            "nodes":nodes,"edges":edges}


def graph_geometry(graph):
    # 将同一坐标图转为设计体块，而非从电影像素重建三维。
    rooms, boxes = [], []
    def box(name,center,size,angle=0):
        boxes.append({"name":name,"center":center,"size":size,"angle":angle})
    by_id={}
    enclosure=graph["parameters"]["enclosure"]
    for idx,node in enumerate(graph["nodes"]):
        x,depth=node["xy"]
        wx,wy=node["scale"]
        x,y=(x-0.5)*35,depth*43
        width=max(1.8,wx*16)
        length=max(1.6,wy*8)
        height=max(1.2,wy*9)*enclosure
        opening=min(width,graph["parameters"]["opening"]*8)
        angle=radians(node["rotation_deg"])
        fid=node["fragment_id"]
        by_id[fid]=(x,y)
        box(f"floor_{idx}_{fid}",[x,y,-0.10],[width,length,0.20],angle)
        category=node["category"]
        if not node["is_scale_figure"]:
            # 长构件、竖向构件和其他物体使用不同的设计代理。
            if category in {"column","railing","bridge"}:
                grain = [min(width,0.55),min(length,0.55),height] if category=="column" else [width,0.25,height*0.42]
                box(f"{category}_{fid}",[x,y,grain[2]/2],grain,angle)
            else:
                wall=max(0.20,(width-opening)/2)
                for side in (-1,1):
                    offset=side*(opening+wall)/2
                    box(f"boundary_{fid}_{side}",[x+offset*cos(angle),y+offset*sin(angle),height/2],
                        [wall,0.22,height],angle)
        rooms.append(dict(x=x,y=y,width=width,opening=opening,height=height,angle=angle,
                          image_id=node["image_id"],fragment_id=fid,concept=category))
    for idx,edge in enumerate(graph["edges"]):
        ax,ay=by_id[edge["from"]]
        bx,by=by_id[edge["to"]]
        dx,dy=bx-ax,by-ay
        length=hypot(dx,dy)
        width=edge["width"]*6
        # 断续关系用两个地面片段展示，其他关系使用完整连接。
        segments=((0.23,0.46),(0.77,0.46)) if edge["interrupted"] else ((0.50,1.0),)
        for j,(t,fraction) in enumerate(segments):
            box(f"connection_{idx}_{j}",[ax+t*dx,ay+t*dy,-0.13],
                [length*fraction,width,0.15],atan2(dy,dx))
    return rooms,boxes
