"""通过本机 Blender MCP 桥接器发送当前模型。"""
import json
from urllib.request import Request, urlopen

COLLECTION = "Cinematic Spatial Misinterpretation"

def send_to_blender(boxes):
    # 只传递应用生成的数值与名称。用户查询不会成为 Blender 代码。
    code = f"""
import bpy
collection = bpy.data.collections.get({COLLECTION!r})
if collection is None:
    collection = bpy.data.collections.new({COLLECTION!r})
    bpy.context.scene.collection.children.link(collection)
for obj in list(collection.objects):
    if obj.get('cinematic_generated'):
        bpy.data.objects.remove(obj, do_unlink=True)
for box in {boxes!r}:
    bpy.ops.mesh.primitive_cube_add(size=1, location=box['center'])
    obj = bpy.context.object
    obj.name = box['name']
    obj['cinematic_generated'] = True
    obj.dimensions = box['size']
    obj.rotation_euler.z = box['angle']
    for original in list(obj.users_collection):
        original.objects.unlink(obj)
    collection.objects.link(obj)
result = {{
    'count': sum(bool(o.get('cinematic_generated')) for o in collection.objects),
    'rooms': [list(o.location) for o in collection.objects if o.name.startswith('floor_')]
}}
"""
    data = dict(jsonrpc="2.0", id=1, method="tools/call", params=dict(
        name="execute_blender_code", arguments=dict(code=code)))
    request = Request("http://127.0.0.1:9191/", data=json.dumps(data).encode(), headers={
        "Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
    # 已安装的本地桥接器采用无状态 HTTP，允许直接发起工具调用。
    with urlopen(request, timeout=8) as response:
        body = response.read().decode()
        if response.headers.get_content_type() == "text/event-stream":
            body = next(line[6:] for line in body.splitlines() if line.startswith("data: "))
    reply = json.loads(body)
    tool = reply.get("result", {})
    payload = tool.get("structuredContent") or {}
    if tool.get("isError") or payload.get("status") != "ok":
        raise RuntimeError("Blender MCP 未确认生成结果。请检查 Blender 的 MCP 扩展。")
    result = payload["result"]
    # 旧版三房间与新图模型均按导出中的楼板数验证。
    expected = sum(b["name"].startswith("floor_") for b in boxes)
    if result["count"] != len(boxes) or len(result["rooms"]) != expected:
        raise RuntimeError("Blender 返回的体块数量和预期不符。")
    return result
