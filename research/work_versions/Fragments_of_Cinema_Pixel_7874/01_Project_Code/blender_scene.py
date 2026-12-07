"""在 Blender 中依据导出的 JSON 重建体块。"""
import json
import sys
from pathlib import Path

import bpy

# 命令行将 composition.json 放在 -- 后面。
path = Path(sys.argv[sys.argv.index("--")+1])
data = json.loads(path.read_text())
name = "Cinematic Spatial Misinterpretation"
collection = bpy.data.collections.get(name)
if collection is None:
    collection = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(collection)

# 只替换本脚本创建的体块，保留场景中的其它对象。
for obj in list(collection.objects):
    if obj.get("cinematic_generated"):
        bpy.data.objects.remove(obj, do_unlink=True)
for box in data["boxes"]:
    bpy.ops.mesh.primitive_cube_add(size=1, location=box["center"])
    obj = bpy.context.object
    obj.name = box["name"]
    obj["cinematic_generated"] = True
    obj.dimensions = box["size"]
    obj.rotation_euler.z = box["angle"]
    for old in list(obj.users_collection):
        old.objects.unlink(obj)
    collection.objects.link(obj)

if "--" in sys.argv and len(sys.argv[sys.argv.index("--")+1:]) > 1:
    bpy.ops.wm.save_as_mainfile(filepath=str(Path(sys.argv[-1]).resolve()))
