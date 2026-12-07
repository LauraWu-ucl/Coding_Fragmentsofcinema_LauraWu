"""独立的布局契约、复核来源校验与透明 PNG 渲染。"""
import base64
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path
from threading import RLock

from PIL import Image, PngImagePlugin
from vendor.spatial_representation import build_spatial_graph

ROOT = Path(__file__).resolve().parent
CATALOG = json.loads((ROOT / 'fixtures/catalog.json').read_text())
BY_ID = {f['fragment_id']: f for f in CATALOG}
SCHEMA = 'fragments-of-cinema.montage/1.0'
BLOCKS = (4, 8, 12, 16, 24, 32)
MODEL_LOCK = RLock()
_MODEL = None


def asset_path(asset):
    # 文件路径只来自复核清单，布局 JSON 不能指定任意本机文件。
    return ROOT / asset['url'].lstrip('/')


def pixelate_color(piece, block):
    # 复用 pixel_mode.py 的预乘透明度算法；原始 alpha 逐像素恢复。
    rgba = piece.convert('RGBA')
    w, h = rgba.size
    cols, rows = (w + block - 1) // block, (h + block - 1) // block
    padded = Image.new('RGBa', (cols * block, rows * block))
    padded.paste(rgba.convert('RGBa'))
    reduced = padded.resize((cols, rows), Image.Resampling.BOX).convert('RGBA')
    crisp = reduced.resize(padded.size, Image.Resampling.NEAREST).crop((0, 0, w, h))
    crisp.putalpha(rgba.getchannel('A'))
    return crisp


def pixel_asset(fid, block):
    if fid not in BY_ID or block not in BLOCKS:
        raise ValueError('Unknown fragment or unsupported pixel block size.')
    with Image.open(asset_path(BY_ID[fid]['assets']['cutout'])) as image:
        data = BytesIO()
        pixelate_color(image, block).save(data, format='PNG')
        return data.getvalue()


def clip_scores(query):
    data = json.loads((ROOT / 'fixtures/clip_scores.json').read_text())
    prompt = query.strip().lower()
    if prompt in data['prompt_scores']:
        return dict(zip(data['fragment_ids'], data['prompt_scores'][prompt])), 'cached local CLIP inference'
    # 自定义文本只运行本地推理；缺少权重时返回明确错误，不生成伪造分数。
    with MODEL_LOCK:
        import torch
        import open_clip
        from torch.nn.functional import normalize
        global _MODEL
        checkpoint = Path(data['checkpoint'])
        if not checkpoint.is_file():
            raise ValueError('Custom prompts require the existing local checkpoint. Use a preset concept.')
        if _MODEL is None:
            torch.set_num_threads(4)
            model, _, _ = open_clip.create_model_and_transforms('ViT-B-32', pretrained=str(checkpoint))
            _MODEL = model.eval()
        with torch.inference_mode():
            text = normalize(_MODEL.encode_text(open_clip.get_tokenizer('ViT-B-32')([query])).float(), dim=-1)
            scores = (torch.tensor(data['image_vectors']) @ text.T).flatten().tolist()
        return dict(zip(data['fragment_ids'], scores)), 'live local CLIP inference'


def generate(query='isolation', seed=42, count=5, rule='isolation', selected_ids=None):
    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 300:
        raise ValueError('Enter a concept between 1 and 300 characters.')
    if rule not in ('isolation', 'openness', 'tension', 'fragmentation'):
        raise ValueError('Unknown composition rule.')
    if type(seed) is not int or not 0 <= seed <= 999999:
        raise ValueError('Seed must be an integer from 0 to 999999.')
    if type(count) is not int or not 2 <= count <= 7:
        raise ValueError('Choose 2–7 fragments.')
    if selected_ids is not None and (not isinstance(selected_ids, list) or any(not isinstance(i, str) or i not in BY_ID for i in selected_ids) or len(selected_ids) != len(set(selected_ids))):
        raise ValueError('Source selection must contain unique verified fragment IDs.')
    pool = CATALOG if selected_ids is None else [BY_ID[i] for i in selected_ids]
    if len(pool) < 2:
        raise ValueError('Select at least two source fragments.')
    scores, inference = clip_scores(query)
    chosen = []
    while pool and len(chosen) < count:
        # 沿用原选择器的相关性与影片、类别多样性惩罚，避免单一影片垄断。
        def priority(f):
            film = f['source_derived']['film_provenance']['film_title']
            return scores[f['fragment_id']] - .06 * any(x['source_derived']['film_provenance']['film_title'] == film for x in chosen) - .04 * any(x['architectural_category'] == f['architectural_category'] for x in chosen)
        best = max(pool, key=priority)
        chosen.append(best)
        pool = [x for x in pool if x['fragment_id'] != best['fragment_id']]
    legacy = [{'image_id': f['source_scene_id'], 'label': f['architectural_category'], 'prompt': f['source_derived']['segmentation']['prompt'],
               'rank': i + 1, 'cutout': str(asset_path(f['assets']['cutout']))} for i, f in enumerate(chosen)]
    graph = build_spatial_graph(legacy, seed, rule, 0)
    nodes = {n['image_id']: n for n in graph['nodes']}
    fragments = []
    for f in chosen:
        n = nodes[f['source_scene_id']]
        w, h = n['scale'][0] * 2400, n['scale'][1] * 1440
        fragments.append({**deepcopy(f), 'position': {'x': round(n['xy'][0] * 2400, 3), 'y': round(610 + n['xy'][1] * 750 - h / 2, 3)},
                          'rotation': -n['rotation_deg'], 'scale': {'x': w / f['base_size'][0], 'y': h / f['base_size'][1]},
                          'layer_order': graph['nodes'].index(n), 'deleted': False,
                          'authored': {'name': f['architectural_category'].title(), 'notes': '', 'architectural_category': f['architectural_category'], 'attributes': {}},
                          'arrangement': {'clip_score': scores[f['fragment_id']], 'origin': 'CLIP retrieval + existing seeded composition rule'}})
    return {'schema_version': SCHEMA, 'title': 'Untitled cinematic study',
            'canvas': {'width': 2400, 'height': 1440, 'background': '#dcd3c1', 'transparent': False},
            'render': {'mode': 'original', 'pixel_block_size': 12},
            'coordinate_system': {'unit': 'canvas_px', 'origin': 'top_left', 'position_anchor': 'fragment_center', 'rotation': 'clockwise_degrees', 'scale': 'source_cutout_multiplier'},
            'generation': {'query': query.strip(), 'seed': seed, 'rule': rule, 'inference': inference, 'model': 'OpenCLIP ViT-B-32 / laion2b_s34b_b79k',
                           'layout': 'Reused build_spatial_graph; authored design heuristic, not inferred architecture.'},
            'fragments': fragments, 'connections': [],
            'connectivity_policy': 'Only explicit authored connections define architecture. Proximity, overlap and layer order imply no connectivity.',
            'authored': {'attributes': {}}}


def finite_number(value, lower, upper, name):
    if type(value) not in (float, int) or not math.isfinite(value) or not lower <= value <= upper:
        raise ValueError(f'Invalid {name}; expected a finite number between {lower} and {upper}.')


def validate(data):
    # 整体校验先于替换编辑器状态；错误文件不会破坏当前工作。
    if not isinstance(data, dict) or data.get('schema_version') != SCHEMA:
        raise ValueError('Unsupported montage schema. Expected fragments-of-cinema.montage/1.0.')
    if not isinstance(data.get('title'), str) or len(data['title']) > 200:
        raise ValueError('Invalid title.')
    # 检查界面重载所需字段，避免只有版本号正确的不完整文档替换当前工作。
    required_objects = ('canvas', 'render', 'generation', 'authored')
    if any(not isinstance(data.get(key), dict) for key in required_objects):
        raise ValueError('Missing canvas, render, generation or authored document state.')
    generation = data['generation']
    if not isinstance(generation.get('query'), str) or not 1 <= len(generation['query']) <= 300 or type(generation.get('seed')) is not int or not 0 <= generation['seed'] <= 999999 or generation.get('rule') not in ('isolation', 'openness', 'tension', 'fragmentation'):
        raise ValueError('Invalid generation metadata.')
    if not isinstance(data['authored'].get('attributes'), dict):
        raise ValueError('Document authored attributes must be an object.')
    canvas = data['canvas']
    for key in ('width', 'height'):
        if type(canvas[key]) is not int or not 64 <= canvas[key] <= 4096:
            raise ValueError('Canvas dimensions must be integers between 64 and 4096.')
    import re
    if not isinstance(canvas['background'], str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', canvas['background']):
        raise ValueError('Invalid canvas color.')
    if type(canvas['transparent']) is not bool:
        raise ValueError('Invalid transparency flag.')
    if data['render']['mode'] not in ('original', 'pixel') or data['render']['pixel_block_size'] not in BLOCKS:
        raise ValueError('Invalid render mode or pixel block size.')
    expected_coords = {'unit': 'canvas_px', 'origin': 'top_left', 'position_anchor': 'fragment_center', 'rotation': 'clockwise_degrees', 'scale': 'source_cutout_multiplier'}
    if data.get('coordinate_system') != expected_coords:
        raise ValueError('Unsupported coordinate system.')
    fragments = data['fragments']
    if not isinstance(fragments, list) or not 1 <= len(fragments) <= 7:
        raise ValueError('This prototype accepts 1–7 verified fragments.')
    ids, orders = set(), set()
    for f in fragments:
        fid = f['fragment_id']
        if fid not in BY_ID or fid in ids:
            raise ValueError('Unknown or duplicate fragment ID.')
        ids.add(fid)
        canonical = BY_ID[fid]
        # 来源字段只读；作者属性独立存放，不能覆盖影片来源与掩膜记录。
        for key in ('source_scene_id', 'architectural_category', 'base_size', 'assets', 'source_derived'):
            if f.get(key) != canonical[key]:
                raise ValueError(f'Immutable provenance or mask changed: {fid} / {key}.')
        for axis in ('x', 'y'):
            finite_number(f['position'][axis], -16384, 16384, 'position')
            finite_number(f['scale'][axis], .02, 20, 'scale')
        finite_number(f['rotation'], -36000, 36000, 'rotation')
        if type(f['layer_order']) is not int or not 0 <= f['layer_order'] < len(fragments) or f['layer_order'] in orders:
            raise ValueError('Layer order must be a unique contiguous integer.')
        orders.add(f['layer_order'])
        if type(f['deleted']) is not bool or not isinstance(f['authored'], dict):
            raise ValueError('Invalid fragment editor state.')
        for key in ('name', 'notes', 'architectural_category'):
            if not isinstance(f['authored'].get(key), str) or len(f['authored'][key]) > 10000:
                raise ValueError('Invalid authored attributes.')
        if not isinstance(f['authored'].get('attributes'), dict):
            raise ValueError('Authored attributes must be an object.')
    edges = data['connections']
    if not isinstance(edges, list) or len(edges) > 100:
        raise ValueError('Too many connections.')
    edge_ids, pairs = set(), set()
    for edge in edges:
        pair = tuple(sorted([edge['from'], edge['to']]))
        if edge['from'] not in ids or edge['to'] not in ids or edge['from'] == edge['to'] or pair in pairs:
            raise ValueError('Invalid, duplicate or dangling connection.')
        if not isinstance(edge['id'], str) or edge['id'] in edge_ids or edge.get('origin') != 'authored':
            raise ValueError('Connections must have unique IDs and authored origin.')
        if edge['kind'] not in ('passage', 'adjacency', 'threshold', 'sightline') or type(edge['enabled']) is not bool:
            raise ValueError('Invalid connection type or status.')
        if not isinstance(edge.get('attributes'), dict):
            raise ValueError('Connection attributes must be an object.')
        pairs.add(pair)
        edge_ids.add(edge['id'])
    bundle = data.get('asset_bundle', {})
    if not isinstance(bundle, dict):
        raise ValueError('Portable asset bundle must be an object.')
    if bundle:
        # 便携 JSON 包含原始字节；导入时同时验证 SHA256 与复核清单。
        if set(bundle) != ids:
            raise ValueError('Portable asset bundle must cover every fragment, including deleted fragments.')
        for fid, roles in bundle.items():
            if set(roles) != {'source', 'mask', 'cutout'}:
                raise ValueError('Incomplete source/mask/cutout asset bundle.')
            for role, uri in roles.items():
                if not isinstance(uri, str) or not uri.startswith(('data:image/png;base64,', 'data:image/jpeg;base64,')):
                    raise ValueError('Invalid portable image.')
                binary = base64.b64decode(uri.split(',', 1)[1], validate=True)
                if sha256(binary).hexdigest() != BY_ID[fid]['assets'][role]['sha256']:
                    raise ValueError('Portable image hash does not match verified source.')
    return data


def render_png(data):
    validate(data)
    c = data['canvas']
    canvas = Image.new('RGBA', (c['width'], c['height']), (0, 0, 0, 0) if c['transparent'] else c['background'])
    for f in sorted(data['fragments'], key=lambda f: f['layer_order']):
        if f['deleted']:
            continue
        with Image.open(asset_path(BY_ID[f['fragment_id']]['assets']['cutout'])) as original:
            piece = original.convert('RGBA')
        if data['render']['mode'] == 'pixel':
            piece = pixelate_color(piece, data['render']['pixel_block_size'])
        # 使用全画布逆仿射变换，避免先放大超大片段占用大量内存。
        theta = math.radians(f['rotation'])
        co, si = math.cos(theta), math.sin(theta)
        sx, sy = f['scale']['x'], f['scale']['y']
        x, y = f['position']['x'], f['position']['y']
        a, b, d, e = co / sx, si / sx, -si / sy, co / sy
        matrix = (a, b, piece.width / 2 - a * x - b * y, d, e, piece.height / 2 - d * x - e * y)
        layer = piece.transform(canvas.size, Image.Transform.AFFINE, matrix, Image.Resampling.BICUBIC)
        canvas.alpha_composite(layer)
    info = PngImagePlugin.PngInfo()
    # PNG 内嵌当前结构与来源，连接仅作为元数据，编辑器辅助线不烘焙到图像。
    info.add_itxt('FragmentsOfCinema', json.dumps({k: v for k, v in data.items() if k != 'asset_bundle'}, ensure_ascii=False))
    output = BytesIO()
    canvas.save(output, format='PNG', pnginfo=info)
    return output.getvalue()
