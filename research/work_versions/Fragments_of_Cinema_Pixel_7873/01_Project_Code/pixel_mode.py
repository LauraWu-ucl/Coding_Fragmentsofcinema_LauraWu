"""像素模式是可撤销的显示实验，共享原蒙版、构件和空间图。"""
from pathlib import Path
import json
import tempfile

import gradio as gr
from PIL import Image, PngImagePlugin

BLOCK_SIZES = (4, 8, 12, 16, 24, 32)


def pixelate_color(piece, block):
    # 将颜色对齐到整数像素块；先预乘透明度，避免边缘带入透明像素的颜色。
    if block not in BLOCK_SIZES:
        raise ValueError("Choose one of the supported pixel block sizes.")
    rgba = piece.convert("RGBA")
    w,h = rgba.size
    cols,rows = (w+block-1)//block,(h+block-1)//block
    size = cols*block,rows*block
    padded = Image.new("RGBa",size)
    padded.paste(rgba.convert("RGBa"))
    reduced = padded.resize((cols,rows),Image.Resampling.BOX).convert("RGBA")
    crisp = reduced.resize(size,Image.Resampling.NEAREST).crop((0,0,w,h))
    # 逐像素恢复原透明度；粗化颜色，不移动或扩大轮廓。
    crisp.putalpha(rgba.getchannel("A"))
    return crisp


def render_variant(composition, block):
    # 从当前作品的原始空间图重新合成，仅在绘制时调整颜色。
    from object_montage import compose_graph
    path=Path(composition)
    data=json.loads(path.read_text(encoding="utf-8"))
    if not data.get("spatial_graph") or not data.get("fragments"):
        raise ValueError("Generate a SAM silhouette montage before using Pixel Mode.")
    original=path.with_name(path.name.replace("composition-","silhouette-",1)).with_suffix(".png")
    if not original.is_file():
        raise FileNotFoundError("The original silhouette montage is unavailable.")
    transformed=path.with_name(f"{original.stem}-pixel-{block}px.png")
    if not transformed.exists():
        scene,_=compose_graph(data["spatial_graph"],data["fragments"],
                              layer_style=lambda piece:pixelate_color(piece,block))
        annotation=PngImagePlugin.PngInfo()
        # PNG 自带来源清单，与原来的 JSON 和三维下载互不覆盖。
        annotation.add_itxt("FragmentsOfCinema",json.dumps({
            "kind":"Visual experiment; no new inference","pixel_block_size":block,
            "original_montage":original.name,"source_composition":path.name,"query":data["query"],
            "fragments":[{k:f.get(k) for k in ("image_id","fragment_id","rank","label","provenance")}
                         for f in data["fragments"]]},ensure_ascii=False))
        with tempfile.NamedTemporaryFile(dir=path.parent,suffix=".png",delete=False) as scratch:
            pending=Path(scratch.name)
        try:
            scene.save(pending,pnginfo=annotation)
            pending.replace(transformed)
        finally:
            pending.unlink(missing_ok=True)
    return str(original),str(transformed)


def add_comparison(toggle, size, composition):
    # 独立对照面板保留默认 Montage、普通 PNG 及三维导出。
    with gr.Group(visible=False,elem_classes=["research-study"],elem_id="pixel-comparison") as panel:
        gr.Markdown("## Pixel Mode comparison",elem_classes=["panel-heading"])
        status=gr.Markdown()
        with gr.Row():
            original=gr.Image(label="Original SAM montage",interactive=False,elem_classes=["exhibition-image"])
            pixel=gr.Image(label="Pixel Mode · visual experiment",interactive=False,elem_classes=["exhibition-image"])
        download=gr.File(label="Download Pixel Mode PNG",interactive=False,visible=False)

    def update(enabled,block,current):
        hidden=gr.update(value=None,visible=False)
        if not enabled:
            return gr.update(visible=False),None,None,hidden,""
        if not current:
            return gr.update(visible=True),None,None,hidden,"Generate a SAM silhouette montage to begin."
        try:
            normal,changed=render_variant(current,int(block))
        except (OSError,ValueError,KeyError) as error:
            return gr.update(visible=True),None,None,hidden,f"Pixel Mode unavailable: {error}"
        return (gr.update(visible=True),normal,changed,gr.update(value=changed,visible=True),
                f"**{block} px blocks** · Visual experiment using existing SAM fragments and their original alpha masks.")

    for event in (toggle.input,size.input,composition.change):
        event(update,[toggle,size,composition],[panel,original,pixel,download,status],
              concurrency_id="render",show_progress="full",api_name=False)
