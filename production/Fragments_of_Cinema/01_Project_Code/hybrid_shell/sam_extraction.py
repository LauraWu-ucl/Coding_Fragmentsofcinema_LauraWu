"""真实 SAM 交互提取：只读原图、缓存特征、验证输出并保存可追溯片段。"""
from pathlib import Path
from threading import RLock
from collections import OrderedDict
from datetime import datetime, timezone
import hashlib
import json
import math
import re
import uuid


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class ExtractionService:
    def __init__(self, data, root):
        self.data, self.root = data, Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = RLock()
        self.predictor = None
        self.features = OrderedDict()
        self.model_hash = None

    def load_model(self):
        # 复用既有模型加载器和本地检查点；不触发下载，首次推理才加载。
        if self.predictor is None:
            import object_montage as om
            import torch
            torch.set_num_threads(4)
            path = om.sam_path()
            model = om.sam_model(path)
            predictor = model._smart_load('predictor')(overrides=dict(
                task='segment', mode='predict', model=str(path), imgsz=1024,
                device='cpu', verbose=False, save=False))
            predictor.setup_model(model=model.model, verbose=False)
            self.predictor = predictor
            self.model_hash = digest(path)

    def prompts(self, payload, width, height):
        # 坐标以原始像素为单位，拒绝越界、非有限数字和无效框。
        def number(v, maximum):
            if isinstance(v, bool) or not isinstance(v, (float, int)) or not math.isfinite(v) or not 0 <= v < maximum:
                raise ValueError('Prompt coordinates are outside the source image')
            return round(float(v), 3)
        values = payload.get('points', [])
        if not isinstance(values, list) or len(values) > 64:
            raise ValueError('Use at most 64 points')
        points = []
        for p in values:
            if not isinstance(p, dict):
                raise ValueError('Each point must contain x, y and label')
            if p.get('label') not in (0, 1):
                raise ValueError('Point label must be positive (1) or negative (0)')
            points.append(dict(x=number(p['x'], width), y=number(p['y'], height), label=int(p['label'])))
        box = payload.get('box')
        if box is not None:
            if not isinstance(box, list) or len(box) != 4:
                raise ValueError('Box must contain four coordinates')
            box = [number(v, width if i % 2 == 0 else height) for i, v in enumerate(box)]
            if box[2] - box[0] < 2 or box[3] - box[1] < 2:
                raise ValueError('Bounding box is too small or reversed')
        if box is None and not any(p['label'] == 1 for p in points):
            raise ValueError('Add a positive point or draw a bounding box first')
        return dict(points=points, box=box)

    def run(self, document, payload):
        from PIL import Image, ImageOps
        import numpy as np
        import torch
        source = payload['source_id']
        if source not in document['state']['selection']:
            raise ValueError('Choose a scene selected in the current project')
        record = self.data.record(source, verify_hash=True)
        path = Path(record['media']['image_path'])
        image = ImageOps.exif_transpose(Image.open(path)).convert('RGB')
        prompts = self.prompts(payload, *image.size)
        with self.lock, torch.inference_mode():
            self.load_model()
            spec = dict(project_id=document['project_id'], source_id=source,
                        source_sha256=digest(path), model_sha256=self.model_hash,
                        prompts=prompts, version=1)
            identity = hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()
            folder = self.root / identity
            if (folder / 'run.json').exists():
                result = json.loads((folder / 'run.json').read_text())
                result['cache'] = 'mask cache'
                return result
            key = spec['source_sha256'] + self.model_hash
            hit = key in self.features
            if not hit:
                self.predictor.set_image(np.array(image)[:, :, ::-1].copy())
                self.features[key] = self.predictor.features
                while len(self.features) > 4:
                    self.features.popitem(last=False)
            self.features.move_to_end(key)
            points = prompts['points']
            masks, boxes = self.predictor.inference_features(
                self.features[key], (image.height, image.width),
                bboxes=[prompts['box']] if prompts['box'] else None,
                points=[[[p['x'], p['y']] for p in points]] if points else None,
                labels=[[p['label'] for p in points]] if points else None,
                multimask_output=True)
            masks, scores = masks.cpu().numpy(), boxes[:, 4].cpu().tolist()
            folder.mkdir(exist_ok=True)
            candidates = []
            for i, (mask, score) in enumerate(zip(masks, scores)):
                mask = mask.astype(bool)
                ys, xs = np.where(mask)
                count = int(mask.sum())
                coverage = count / mask.size
                bbox = [int(xs.min()), int(ys.min()), int(xs.max())+1, int(ys.max())+1] if count else [0, 0, 1, 1]
                fill = count / max(1, (bbox[2]-bbox[0])*(bbox[3]-bbox[1]))
                borders = sum(bool(edge.mean() > .9) for edge in [mask[0], mask[-1], mask[:, 0], mask[:, -1]])
                reason = 'Empty or tiny mask' if count < 16 else ('Mask covers almost the entire source' if coverage >= .95 or (borders == 4 and fill > .9) else None)
                # 原图像素不重绘：仅把真实二值掩膜写入 alpha，并保留两像素透明边距。
                rgba = image.convert('RGBA')
                rgba.putalpha(Image.fromarray(mask.astype('uint8')*255))
                crop = [max(0,bbox[0]-2), max(0,bbox[1]-2), min(image.width,bbox[2]+2), min(image.height,bbox[3]+2)]
                mask_path, cut_path = folder/f'{i}-mask.png', folder/f'{i}-cutout.png'
                Image.fromarray(mask.astype('uint8')*255).save(mask_path)
                rgba.crop(crop).save(cut_path)
                candidates.append(dict(index=i, predicted_mask_quality=float(score), coverage=coverage,
                    bbox_fill=fill, bbox=bbox, crop_bbox=crop, accepted=reason is None,
                    rejection_reason=reason, mask_sha256=digest(mask_path), cutout_sha256=digest(cut_path),
                    mask_url=f'/api/extraction/assets/{identity}/{i}/mask.png',
                    cutout_url=f'/api/extraction/assets/{identity}/{i}/cutout.png'))
            result = dict(**spec, run_id=identity, candidates=candidates, source_size=list(image.size),
                          created_at=datetime.now(timezone.utc).isoformat(), cache='image embedding cache' if hit else 'new image embedding')
            temp = folder/'run.tmp'
            temp.write_text(json.dumps(result, ensure_ascii=False, indent=2))
            temp.replace(folder/'run.json')
            return result

    def load_run(self, identity):
        if not isinstance(identity, str) or not re.fullmatch(r'[a-f0-9]{64}', identity):
            raise ValueError('Invalid extraction run ID')
        return json.loads((self.root/identity/'run.json').read_text())

    def asset(self, identity, index, kind):
        run = self.load_run(identity)
        if kind not in ('mask.png', 'cutout.png') or str(index) not in [str(c['index']) for c in run['candidates']]:
            raise ValueError('Invalid extraction asset')
        return self.root/identity/f'{index}-{kind}'

    def verified_fragment(self, state, project_id, payload):
        # 客户端只能引用真实推理记录，不能提交伪造掩膜或任意文件路径。
        run = self.load_run(payload['run_id'])
        if run['project_id'] != project_id or run['source_id'] not in state['selection']:
            raise ValueError('Extraction does not belong to this project selection')
        index = payload['candidate_index']
        if type(index) is not int:
            raise ValueError('Invalid candidate index')
        candidate = next((c for c in run['candidates'] if c['index'] == index), None)
        if not candidate or not candidate['accepted']:
            raise ValueError('This mask cannot be confirmed')
        source = self.data.record(run['source_id'], verify_hash=True)
        if digest(source['media']['image_path']) != run['source_sha256']:
            raise ValueError('Original image changed; rerun extraction')
        for kind in ('mask', 'cutout'):
            if digest(self.asset(run['run_id'], index, kind+'.png')) != candidate[kind+'_sha256']:
                raise ValueError('Extraction asset changed; rerun extraction')
        # 名称和分类仍需严格校验类型，不能把任意 JSON 当作标签。
        if not isinstance(payload.get('name'), str) or not isinstance(payload.get('category'), str):
            raise ValueError('Name and category must be text')
        name, category = payload['name'].strip(), payload['category'].strip()
        if not 1 <= len(name) <= 120 or category not in ('Doorway','Arch','Staircase','Corridor','Column','Window','Wall','Room','Furniture','Human figure','Other'):
            raise ValueError('Provide a name and an architectural category')
        return dict(fragment_id='sam:'+str(uuid.uuid4()), source_id=run['source_id'],
            name=name, category=category, category_origin='human_authored', status='confirmed',
            source_provenance=source['metadata'], source_sha256=run['source_sha256'],
            source_image_reference=source['media'], run_id=run['run_id'], candidate_index=index,
            model=dict(name='SAM 2.1 base', checkpoint_sha256=run['model_sha256'], device='cpu'),
            prompts=run['prompts'], mask=candidate, created_at=datetime.now(timezone.utc).isoformat())
