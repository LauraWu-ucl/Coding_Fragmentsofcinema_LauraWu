"""角色体素实验：真实 SAM 前景、原像素采样，以及明确标注的程序化人体补全。"""
import hashlib
import json
import sys
import threading
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from .retrieval import ROOT, DATA, now, raw_get, allowed

PROJECT = ROOT.parents[2]
sys.path.insert(0, str(PROJECT / '01_Project_Code'))
sys.path.insert(0, str(PROJECT / '01_Project_Code/hybrid_shell'))
from sam_extraction import ExtractionService, digest

SAM = ExtractionService(None, DATA / 'sam')
SAVE_LOCK = threading.Lock()


def reference(record):
    selected = record.get('selected_image_id')
    candidate = next((x for x in record['images'] if x['image_id'] == selected), None)
    if not candidate:
        raise ValueError('Select a character reference image first.')
    folder = DATA / 'references' / candidate['sha256']; folder.mkdir(parents=True, exist_ok=True)
    path = folder / 'reference.png'
    if not path.exists():
        if not allowed(candidate['image_url']):
            raise ValueError('Original reference access is unavailable or disallowed.')
        body, _, final = raw_get(candidate['image_url'])
        if hashlib.sha256(body).hexdigest() != candidate['sha256']:
            raise ValueError('The remote reference changed. Retrieve and review it again; no image was substituted.')
        (folder / 'original.source').write_bytes(body)
        # 保留原始分辨率和原始 RGB；SAM 使用无损 PNG，不使用 P0 的 JPEG 缩略图采色。
        import io
        image = ImageOps.exif_transpose(Image.open(io.BytesIO(body))).convert('RGB')
        image.save(path)
        (folder / 'source.json').write_text(json.dumps({**candidate, 'resolved_url': final, 'saved_at': now()}, indent=2))
    return candidate, path


def segment(record, payload):
    import torch
    candidate, path = reference(record)
    image = Image.open(path).convert('RGB')
    if max(image.size) > 5000:
        raise ValueError('This reference exceeds the lightweight prototype resolution limit.')
    values = {'points': payload.get('points') or [{'x': image.width * .5, 'y': image.height * .45, 'label': 1}], 'box': payload.get('box')}
    prompts = SAM.prompts(values, *image.size)
    with SAM.lock, torch.inference_mode():
        # 直接复用生产 SAM 加载器、提示校验与特征缓存机制；仅写入本实验目录。
        SAM.load_model()
        spec = {'character_id': record['character_id'], 'image_id': candidate['image_id'], 'source_sha256': digest(path),
                'original_sha256': candidate['sha256'], 'model_sha256': SAM.model_hash, 'prompts': prompts, 'version': 1}
        identity = hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()
        folder = DATA / 'sam' / identity
        if (folder / 'run.json').exists():
            return json.loads((folder / 'run.json').read_text())
        key = spec['source_sha256'] + SAM.model_hash
        if key not in SAM.features:
            SAM.predictor.set_image(np.array(image)[:, :, ::-1].copy())
            SAM.features[key] = SAM.predictor.features
            while len(SAM.features) > 3:
                SAM.features.popitem(last=False)
        SAM.features.move_to_end(key)
        points = prompts['points']
        masks, boxes = SAM.predictor.inference_features(SAM.features[key], (image.height, image.width),
            bboxes=[prompts['box']] if prompts['box'] else None,
            points=[[[p['x'], p['y']] for p in points]] if points else None,
            labels=[[p['label'] for p in points]] if points else None, multimask_output=True)
        folder.mkdir(parents=True, exist_ok=True)
        candidates = []
        for i, (mask, quality) in enumerate(zip(masks.cpu().numpy(), boxes[:, 4].cpu().tolist())):
            mask = mask.astype(bool); ys, xs = np.where(mask); coverage = float(mask.mean())
            valid = len(xs) > 100 and .005 < coverage < .94
            bounds = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1] if len(xs) else [0,0,1,1]
            rgba = image.convert('RGBA'); rgba.putalpha(Image.fromarray(mask.astype('uint8') * 255))
            rgba.save(folder / f'{i}-cutout.png'); Image.fromarray(mask.astype('uint8') * 255).save(folder / f'{i}-mask.png')
            candidates.append({'index': i, 'quality': float(quality), 'coverage': coverage, 'valid': valid, 'bounds': bounds,
                'reason': None if valid else 'Mask is empty, too small or nearly a full frame; refine the person prompt.',
                'mask_url': f'/character-assets/sam/{identity}/{i}-mask.png', 'cutout_url': f'/character-assets/sam/{identity}/{i}-cutout.png'})
        result = {**spec, 'run_id': identity, 'candidates': candidates, 'created_at': now(), 'source_size': list(image.size),
                  'reference_url': '/character-assets/references/' + candidate['sha256'] + '/reference.png'}
        (folder / 'run.json').write_text(json.dumps(result, indent=2))
        return result


def skin_pixels(rgb):
    r, g, b = [rgb[..., i].astype(float) for i in range(3)]
    return (r > 65) & (g > 38) & (b > 20) & (r > g * 1.05) & (r > b * 1.12) & (r - g < 115) & (r < g * 2.6)


def colour(pixels):
    if not len(pixels):
        raise ValueError('No foreground pixels in the selected sampling region.')
    # 量化后选取最常见颜色对应的真实像素，不把透明背景或均值伪装成源像素。
    bins = pixels.astype(int) // 24
    unique, counts = np.unique(bins, axis=0, return_counts=True)
    chosen = unique[np.argmax(counts)]
    subset = pixels[(bins == chosen).all(axis=1)]
    return subset[len(subset) // 2].astype(int).tolist()


def build(record, payload):
    if payload.get('mask_confirmed') is not True:
        raise ValueError('Inspect and confirm the SAM mask before generating.')
    image_record, source_path = reference(record)
    run_id = payload.get('run_id', '')
    import re
    if not re.fullmatch(r'[a-f0-9]{64}', run_id):
        raise ValueError('Run SAM first.')
    run = json.loads((DATA / 'sam' / run_id / 'run.json').read_text())
    if run['character_id'] != record['character_id'] or run['image_id'] != record['selected_image_id']:
        raise ValueError('Reference changed. Segment the newly selected reference first.')
    mask_index = payload.get('mask_index')
    chosen = next((x for x in run['candidates'] if x['index'] == mask_index and x['valid']), None)
    if not chosen:
        raise ValueError('Choose and inspect a valid SAM mask.')
    framing = payload.get('framing', 'upper')
    if framing not in ('full', 'upper', 'portrait'):
        raise ValueError('Invalid reference extent')
    step = float(payload.get('voxel_size', .025))
    if step not in (.02, .025, .035, .05):
        raise ValueError('Choose an available voxel resolution')
    rgb = np.array(Image.open(source_path).convert('RGB'))
    mask = np.array(Image.open(DATA / 'sam' / run_id / f'{mask_index}-mask.png')) > 0
    x0,y0,x1,y1 = chosen['bounds']; w,h = x1-x0,y1-y0
    head = payload.get('head_box')
    if head:
        head = SAM.prompts({'box': head}, rgb.shape[1], rgb.shape[0])['box']
        head = [int(v) for v in head]
    else:
        # 颜色阈值只辅助建议头部位置，不声称是人脸/身体语义检测；可由用户画框修正。
        fraction = {'full': .19, 'upper': .32, 'portrait': .80}[framing]
        upper = np.zeros_like(mask); upper[y0:int(y0+h*fraction),x0:x1] = True
        yy,xx = np.where(mask & upper & skin_pixels(rgb))
        if len(xx) > 30:
            left,right = np.quantile(xx,[.04,.96]); top,bottom = np.quantile(yy,[.03,.97]); fw=max(12,right-left);fh=max(15,bottom-top)
            head = [int(left-fw*.20),max(y0,int(top-fh*.18)),int(right+fw*.20),min(int(y0+h*fraction),int(bottom+fh*.10))]
        else:
            hh = h * {'full': .17,'upper': .35,'portrait': .85}[framing]
            head = [int(x0+w*.25),y0,int(x1-w*.25),int(y0+hh)]
        head = [max(0,head[0]),max(0,head[1]),min(rgb.shape[1]-1,head[2]),min(rgb.shape[0]-1,head[3])]
    hx0,hy0,hx1,hy1=head
    if hx1-hx0<8 or hy1-hy0<8:
        raise ValueError('Head region is too small. Draw a clearer head box.')
    head_mask=np.zeros_like(mask);head_mask[hy0:hy1,hx0:hx1]=True;head_mask &= mask
    head_rgb=rgb[head_mask]
    # 内部面部区域排除领口/外套阴影；肤色采用可见中亮度真实像素而非衣服暗部。
    face_area=np.zeros_like(mask);face_area[int(hy0+(hy1-hy0)*.22):int(hy0+(hy1-hy0)*.82),int(hx0+(hx1-hx0)*.22):int(hx0+(hx1-hx0)*.78)]=True
    skin=rgb[head_mask & face_area & skin_pixels(rgb)]
    if len(skin)>30:skin=skin[skin.mean(axis=1)>=np.percentile(skin.mean(axis=1),45)]
    if not len(head_rgb):raise ValueError('Head box has no SAM foreground. Refine the mask or head box.')
    skin_colour=colour(skin if len(skin)>20 else head_rgb)
    hair_area=np.zeros_like(mask);hair_area[hy0:int(hy0+(hy1-hy0)*.52),hx0:hx1]=True
    hair=rgb[hair_area & mask & ~skin_pixels(rgb)]
    if len(hair):hair=hair[hair.mean(axis=1) <= np.percentile(hair.mean(axis=1),55)]
    hair_colour=colour(hair if len(hair)>10 else head_rgb)
    body_mask=mask.copy();body_mask[:hy1]=False
    body=rgb[body_mask]; observed_body=len(body)>50
    clothing=body if observed_body else head_rgb
    not_skin=clothing[~skin_pixels(clothing)]
    saturated=not_skin[(not_skin.max(axis=1).astype(int)-not_skin.min(axis=1).astype(int)>25)&(not_skin.mean(axis=1)>35)] if len(not_skin) else np.array([])
    coat=colour(saturated if len(saturated)>20 else clothing)
    neutral=clothing[(clothing.max(axis=1).astype(int)-clothing.min(axis=1).astype(int)<25)&(clothing.mean(axis=1)<65)]
    dark=colour(neutral if len(neutral)>15 else clothing[clothing.mean(axis=1)<=np.percentile(clothing.mean(axis=1),20)])
    bright=clothing[(clothing.min(axis=1)>145)&(clothing.max(axis=1).astype(int)-clothing.min(axis=1).astype(int)<70)]
    shirt=colour(bright if len(bright)>10 else clothing)
    # 全身参考的裤装、鞋面来自各自可见区域；缺失时保留明确的程序化配色假设。
    leg_colour=dark;shoe_colour=dark
    if framing=='full':
        leg_mask=mask.copy();leg_mask[:int(y0+h*.60)]=False;leg_mask[int(y0+h*.91):]=False
        shoe_mask=mask.copy();shoe_mask[:int(y0+h*.92)]=False
        if leg_mask.sum()>20:leg_colour=colour(rgb[leg_mask])
        if shoe_mask.sum()>20:shoe_colour=colour(rgb[shoe_mask])
    palette={'skin':skin_colour,'hair':hair_colour,'coat':coat,'shirt':shirt,'dark':dark,'trousers':leg_colour,'shoes':shoe_colour}
    # 使用已有玩家的立方头、躯干、双臂双腿骨架比例；全部体积为作者补全，不是单图重建。
    parts=[('torso',0,1.12,0,.46,.53,.28,'coat'),('hips',0,.82,0,.36,.18,.25,'dark'),('neck',0,1.43,0,.13,.12,.14,'skin'),
           ('head',0,1.64,0,.32,.34,.28,'skin'),('nose',0,1.63,.167,.05,.06,.055,'skin')]
    for sign in (-1,1):
        parts += [('arm',sign*.30,1.15,0,.15,.45,.19,'coat'),('hand',sign*.30,.87,.015,.13,.13,.16,'skin'),
                  ('leg',sign*.12,.43,0,.16,.72,.19,'trousers'),('shoe',sign*.12,.055,.035,.185,.11,.29,'shoes'),
                  ('ear',sign*.177,1.64,0,.045,.085,.065,'skin'),('hair',sign*.145,1.73,-.04,.055,.22,.25,'hair')]
    parts += [('hair',0,1.79,-.045,.31,.055,.24,'hair'),('hair',0,1.70,-.135,.31,.19,.04,'hair')]
    # 前表面最近邻采样；背面、四肢和看不到的腿仍是独立的立体体积。
    region_pixels={}
    def sample(region,u,v):
        if region not in region_pixels:
            a,b,c,d=region; yy,xx=np.where(mask[b:d,a:c]);region_pixels[region]=(xx+a,yy+b)
        xs,ys=region_pixels[region]
        if not len(xs):return coat
        a,b,c,d=region;px=a+u*(c-a);py=b+v*(d-b);index=np.argmin((xs-px)**2+(ys-py)**2)
        return rgb[ys[index],xs[index]].astype(int).tolist()
    # 中央躯干区域排除边缘双臂与底部双手，避免把手重复印到衣服上。
    body_end=max(hy1+1,int(y0+h*(.60 if framing=='full' else .84)))
    body_region=(int(x0+w*.16),max(y0,min(hy1,y1-2)),int(x1-w*.16),min(y1,body_end))
    occupied={}
    for part,x,y,z,pw,ph,pd,material in parts:
        # 按体素中心是否落在体积内取样，避免浮点外扩把两条腿的间隙填满。
        low=np.ceil((np.array([x,y,z])-np.array([pw,ph,pd])/2)/step-.5-1e-8).astype(int)
        high=np.floor((np.array([x,y,z])+np.array([pw,ph,pd])/2)/step-.5+1e-8).astype(int)+1
        for ix in range(low[0],high[0]):
            for iy in range(max(0,low[1]),high[1]):
                for iz in range(low[2],high[2]):
                    key=(ix,iy,iz);c=palette[material]
                    if part=='head' and iz==high[2]-1:c=sample(tuple(head),(ix-low[0]+.5)/(high[0]-low[0]),1-(iy-low[1]+.5)/(high[1]-low[1]))
                    elif part=='torso' and observed_body and framing!='portrait' and iz==high[2]-1:c=sample(body_region,(ix-low[0]+.5)/(high[0]-low[0]),1-(iy-low[1]+.5)/(high[1]-low[1]))
                    occupied[key]={'part':part,'rgb':c}
    voxels=[[round((x+.5)*step,4),round((y+.5)*step,4),round((z+.5)*step,4),*v['rgb'],v['part']] for (x,y,z),v in occupied.items()]
    cid=record['character_id'].split(':')[1]
    spec={'character_id':record['character_id'],'image_id':image_record['image_id'],'run_id':run_id,'mask_index':mask_index,'head_box':head,'head_box_origin':'manual' if payload.get('head_box') else 'automatic colour-region suggestion','framing':framing,'voxel_size':step,'generator_version':6}
    asset_id=hashlib.sha256(json.dumps(spec,sort_keys=True).encode()).hexdigest()[:24]
    folder=DATA/'characters'/cid/asset_id;folder.mkdir(parents=True,exist_ok=True)
    geometry={'schema':'fragments-of-cinema.voxel-character/0.1','asset_id':asset_id,'voxel_size':step,'voxels':voxels}
    (folder/'geometry.json').write_text(json.dumps(geometry,separators=(',',':')))
    provenance={**spec,'asset_id':asset_id,'created_at':now(),'study_request_id':record['request_id'],'film':record['resolved_film'],
        'source':image_record,'mask_sha256':digest(DATA/'sam'/run_id/f'{mask_index}-mask.png'),'reference_sha256':digest(source_path),
        'mask_review_confirmed':True,'sampling_regions':{'head':head,'clothing':list(body_region)},'palette':palette,'voxel_count':len(voxels),'geometry_url':f'/character-assets/characters/{cid}/{asset_id}/geometry.json',
        'cutout_url':chosen['cutout_url'],'mask_url':chosen['mask_url'],'reference_url':run['reference_url'],
        'image_derived':['Real SAM foreground','Original RGB samples from mask interiors','Nearest-neighbour head/front-clothing surface colours'],
        'procedural':['All 3D anatomy, proportions and depth','Authored head/clothing sampling correspondence (not semantic garment inference)','Back and side surfaces','Symmetric limb pose','Legs and shoes not observed' if framing!='full' else 'Leg geometry and pose; lower colours approximate'],
        'limitations':['No metric or anatomical reconstruction','No face/pose/garment semantic detector; head region and extent are reviewable authored inputs','Occluded features and unseen body are procedural; likeness is approximate']}
    (folder/'asset.json').write_text(json.dumps(provenance,indent=2))
    return provenance


def persist_asset(asset):
    # 稳定角色 ID 下保留各次生成，latest 仅更新指针，不覆盖 P0 画像或旧资产。
    cid=asset['character_id'].split(':')[1];folder=DATA/'characters'/cid
    with SAVE_LOCK:
        path=folder/'latest.json';temp=path.with_suffix('.tmp');temp.write_text(json.dumps(asset,indent=2));temp.replace(path)
