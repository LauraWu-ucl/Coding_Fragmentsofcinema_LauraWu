"""将检索结果与人工设计规则转为可导出的建筑体块。"""
from PIL import Image, ImageDraw
from math import cos, sin, atan2, hypot, radians

# 每种规则依次控制间距、开口、墙高、房间宽度与错位。
RULES = {
    "isolation": (13, 1.4, 3.0, 5, 1),
    "openness": (10, 4, 2.5, 8, 0.5),
    "fragmentation": (11, 2.2, 3.2, 6, 4),
    "enclosure": (10, 1.3, 4, 5, 0.8),
    "verticality": (11, 2.3, 5, 6, 1),
    "repetition": (10, 2.3, 3, 6, 0),
    "tension": (8.2, 0.95, 4.8, 4.2, 0),
    "continuity": (9, 3.4, 3, 6, 0),
}

def distance_parameters(distance):
    # 人工定义的连续变换：离开最高排名时加大间距、收窄门洞并提高墙体。
    fraction = max(0, min(100, distance)) / 100
    return {"spacing_scale": 1 + 0.25*fraction,
            "opening_scale": 1 - 0.30*fraction,
            "height_scale": 1 + 0.20*fraction}


def geometry(query_rule, fragments, distance=0):
    # 查询决定整体规则；每张图最接近的词汇改变对应房间。
    gap, width, height, size, offset = RULES[query_rule]
    shift = distance_parameters(distance)
    gap *= shift["spacing_scale"]
    boxes = []
    rooms = []

    def box(name, x, y, z, w, d, h, angle=0):
        boxes.append(dict(name=name, center=[x, y, z], size=[w, d, h], angle=angle))

    for i, fragment in enumerate(fragments):
        _, image_opening, image_height, image_size, image_offset = RULES[fragment["rule"]]
        x = i * gap
        # 碎片化让房间偏离轴线并交错旋转；张力沿一条紧凑的轴线排列。
        y = (offset + 0.25 * image_offset) if i == 1 and query_rule != "tension" else 0
        angle = radians((-16, 24, -12)[i % 3]) if query_rule == "fragmentation" else 0

        def room_box(name, u, v, z, width, depth, height):
            # 房间构件使用局部坐标，墙、楼板与门洞一起旋转。
            box(name, x + u*cos(angle) - v*sin(angle), y + u*sin(angle) + v*cos(angle),
                z, width, depth, height, angle)
        w = 0.8 * size + 0.2 * image_size
        h = (0.75 * height + 0.25 * image_height) * shift["height_scale"]
        opening = (0.8 * width + 0.2 * image_opening) * shift["opening_scale"]
        rooms.append(dict(x=x, y=y, width=w, opening=opening, height=h, angle=angle,
                          image_id=fragment["image_id"], concept=fragment["concept"]))
        room_box(f"floor_{i}", 0, 0, -0.15, w, w, 0.3)
        if query_rule == "fragmentation":
            # 背墙保留断缝，走道仍连接房间入口。
            for sign in (-1, 1):
                room_box(f"back_{i}_{sign}", sign*w*0.29, w/2-0.1, h/2, w*0.42, 0.2, h)
        else:
            room_box(f"back_{i}", 0, w/2-0.1, h/2, w, 0.2, h)
        # 保留前侧剖切视角；两端偏移门洞与连接走道对齐。
        for direction in (-1, 1):
            for sign in (-1, 1):
                length = (w - opening) / 2
                room_box(f"wall_{i}_{direction}_{sign}", direction*(w/2-0.1),
                         sign*(opening+length)/2, h/2, 0.2, length, h)
        if query_rule == "repetition":
            for j in (-1, 0, 1):
                box(f"column_{i}_{j}", x+j*w/4, y-w/2+0.2, h/2, 0.2, 0.2, h)

    for i, (a, b) in enumerate(zip(rooms, rooms[1:])):
        # 用旋转后的门洞定位走道两端，延伸至室内确保楼板搭接。
        a_edge, b_edge = a["width"]/2 - 0.22, b["width"]/2 - 0.22
        ax = a["x"] + a_edge*cos(a["angle"])
        ay = a["y"] + a_edge*sin(a["angle"])
        bx = b["x"] - b_edge*cos(b["angle"])
        by = b["y"] - b_edge*sin(b["angle"])
        dx, dy = bx-ax, by-ay
        length, direction = hypot(dx, dy), atan2(dy, dx)
        cx, cy = (ax+bx)/2, (ay+by)/2
        passage = min(a["opening"], b["opening"]) * (0.58 if query_rule == "tension" else 0.83)
        box(f"connection_{i}", cx, cy, -0.15, length, passage, 0.3, direction)
        if query_rule == "tension":
            # 窄走道两侧加高墙，保留开放顶部供轴测观察。
            for sign in (-1, 1):
                edge = sign*(passage/2+0.08)
                box(f"compression_wall_{i}_{sign}", cx-edge*sin(direction), cy+edge*cos(direction),
                    1.1, length-0.45, 0.16, 2.2, direction)
    return rooms, boxes

# 使用同一组顶点生成 OBJ 和轴测预览，Z 轴为竖直方向。
FACES = [(0,3,2,1), (4,5,6,7), (0,1,5,4), (1,2,6,5), (2,3,7,6), (3,0,4,7)]

def vertices(box):
    cx, cy, cz = box["center"]
    w, d, h = [v/2 for v in box["size"]]
    c, s = cos(box["angle"]), sin(box["angle"])
    return [(cx+x*c-y*s, cy+x*s+y*c, cz+z)
            for z in (-h,h) for x,y in [(-w,-d),(w,-d),(w,d),(-w,d)]]

def export_obj(boxes, path):
    with path.open("w") as file:
        # 仅修改 OBJ 的展示注释，保留坐标和网格数据。
        file.write("# Fragments of Cinema | Z-up\n")
        for index, box in enumerate(boxes):
            file.write(f"o {box['name']}\n")
            for x,y,z in vertices(box):
                file.write(f"v {x:.6f} {y:.6f} {z:.6f}\n")
            for face in FACES:
                file.write("f " + " ".join(str(index*8+i+1) for i in face) + "\n")

def preview(boxes):
    # 按深度排列体块表面，再绘制轴测图。
    polygons = []
    for box in boxes:
        points = vertices(box)
        for face, tint in zip(FACES, ("#423c34","#d9cdb3","#a18e75","#b6a68c","#9c876b","#746853")):
            corners = [points[i] for i in face]
            depth = sum(x+y-1.4*z for x,y,z in corners)/4
            polygons.append((depth, [(x-y, (x+y)*0.43-z) for x,y,z in corners], tint))
    coords = [p for _, face, _ in polygons for p in face]
    left, right = min(x for x,y in coords), max(x for x,y in coords)
    top, bottom = min(y for x,y in coords), max(y for x,y in coords)
    scale = min(810/(right-left), 350/(bottom-top))
    image = Image.new("RGB", (900,440), "#24221f")
    draw = ImageDraw.Draw(image)
    for _, face, tint in sorted(polygons, reverse=True):
        draw.polygon([(450+(x-(left+right)/2)*scale, 220+(y-(top+bottom)/2)*scale)
                      for x,y in face], fill=tint, outline="#50483e")
    return image
