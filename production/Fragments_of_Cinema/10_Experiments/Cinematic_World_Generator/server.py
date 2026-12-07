"""可复用电影世界适配器：只读项目、审核像素与受保护的 8896 系统。"""
from pathlib import Path
from functools import lru_cache
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlparse,parse_qs
from io import BytesIO
import json,hashlib,sys
import numpy as np
from PIL import Image,ImageOps,ImageEnhance
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1];BENCH=HERE.parent/'Cinematic_Interior'
sys.path.insert(0,str(ROOT/'01_Project_Code/hybrid_shell'))
from semantic_colors import palette,REGIONS
from texture_patch import patch
CONFIG=json.loads((ROOT/'project_config.json').read_text());WORLD=Path(CONFIG['prototypes']['single_world'])/'dist'
# 示例仅选择项目与影片；装配器没有针对影片名称的几何分支。
PRESETS={'belle':dict(project='fe711490-61ad-4a69-b0d9-0ce6b6ce236d',film='BELLE DE JOUR'),'shining':dict(project='79d03b6b-6e69-4745-a02a-bba947474ed1',film='The Shining')}
LOCK=json.loads((HERE/'benchmark-lock.json').read_text())
for filename,digest in LOCK['8896'].items():
 if hashlib.sha256((BENCH/filename).read_bytes()).hexdigest()!=digest:raise ValueError('Protected 8896 benchmark changed: '+filename)
MEDIA={};TEXTURES={};CACHE={}
def verified_assets(document,f):
 fid=f['authored']['attributes'].get('library_fragment_id',f['fragment_id']);ex=document['state'].get('extraction',{}).get('fragments',{}).get(fid)
 result=[]
 for index,role in enumerate(('source','mask','cutout')):
  if ex:
   run=ROOT/'04_Model_Assets/Panoramas_400/SAM_Extraction'/ex['run_id'];p=Path(ex['source_image_reference']['image_path']) if role=='source' else run/f"{ex['candidate_index']}-{role}.png"
  else:
   p=(ROOT/f['assets'][role]['original_path']).resolve()
   if not p.is_relative_to(ROOT):raise ValueError('Asset is outside the existing registry')
  data=p.read_bytes();digest=hashlib.sha256(data).hexdigest()
  if digest!=f['assets'][role]['sha256']:raise ValueError('Verified asset changed: '+fid+' '+role)
  MEDIA[digest]=(data,'image/jpeg' if role=='source' else 'image/png');result.append(data)
 return result

def surface_samples(binary):
 # 图像低方差色块只作材质采样，不声称识别了墙、地板等建筑类别。
 image=ImageOps.exif_transpose(Image.open(BytesIO(binary))).convert('RGB');a=np.asarray(image);h,w=a.shape[:2];pw,ph=max(8,int(w*.035)),max(8,int(h*.055));candidates=[]
 for y in range(int(h*.07),int(h*.92),max(4,ph//2)):
  for x in range(int(w*.05),int(w*.92),max(4,pw//2)):
   pixels=a[y:y+ph,x:x+pw].astype(float);mean=pixels.mean(axis=(0,1));lum=float(mean.mean());sat=float((mean.max()-mean.min())/max(1,mean.max()));std=float(pixels.std(axis=(0,1)).mean());candidates.append(dict(box=[x,y,x+pw,y+ph],mean=mean,lum=lum,sat=sat,std=std,y=y/h))
 result={}
 for role,target in [('wall',128),('plaster',200),('wood',90),('floor',145)]:
  pool=[c for c in candidates if c['lum']>30 and (c['y']>.7 if role=='floor' else c['y']<.63 if role in ('wall','plaster') else True)]
  if role=='floor':pool=[c for c in pool if c['sat']<.23] or pool
  if role=='wood':pool=[c for c in pool if c['mean'][0]>c['mean'][2]+5 and c['lum']<140] or pool
  if role in ('wall','plaster'):pool=[c for c in pool if c['sat']<.4] or pool
  desired=float(np.percentile([c['lum'] for c in pool],85 if role=='plaster' else 60 if role=='wall' else 45))
  selected=min(pool,key=lambda c:c['std']+abs(c['lum']-desired)*.3)
  gain=min(2.3,max(.65,target/selected['lum']));tile=image.crop(selected['box']).resize((32,32),Image.Resampling.NEAREST);tile=ImageEnhance.Brightness(tile).enhance(gain);out=BytesIO();tile.save(out,'PNG');data=out.getvalue();sha=hashlib.sha256(data).hexdigest();TEXTURES[sha]=data
  result[role]=dict(url='/texture/'+sha,crop=selected['box'],gain=round(gain,4),origin='Automatic source patch selection + authored exposure normalization; not segmentation',rgb=np.asarray(tile).mean(axis=(0,1)).round().astype(int).tolist())
 return result

def bundle(world):
 if world not in PRESETS:raise ValueError('Unknown film selection')
 config=PRESETS[world];path=ROOT/'05_Exports/Hybrid_Projects'/config['project']/'project.json';raw=path.read_bytes();key=(world,hashlib.sha256(raw).hexdigest())
 if key in CACHE:return CACHE[key]
 document=json.loads(raw);state=document['state'];instances=[];warnings=[];assets={}
 for f in sorted((state.get('montage') or {}).get('fragments',[]),key=lambda f:(f['layer_order'],f['fragment_id'])):
  if f['deleted'] or not f['assets'].get('mask') or f['source_derived']['film_provenance'].get('film_title','').casefold()!=config['film'].casefold():continue
  node=state.get('translation',{}).get('nodes',{}).get(f['fragment_id']);kind=node.get('type') if node else f['architectural_category'].lower()
  if kind not in (*REGIONS,'staircase'):warnings.append('Unsupported confirmed instance: '+f['fragment_id']);continue
  binaries=verified_assets(document,f);fid=f['authored']['attributes'].get('library_fragment_id',f['fragment_id']);source=f['source_scene_id']
  asset=dict(fragment_id=fid,source_id=source,name=f['authored']['name'],rule=kind,provenance=f['source_derived']['film_provenance'],urls={r:'/media/'+f['assets'][r]['sha256'] for r in ('source','mask','cutout')},hashes={r:f['assets'][r]['sha256'] for r in ('source','mask','cutout')})
  if kind=='staircase':
   preferred=json.loads((WORLD/'assets/source.json').read_text());box=preferred['texture_crop'] if preferred['id']==source and preferred['mask_sha256']==asset['hashes']['mask'] else None
   data=patch(binaries[0],binaries[1],box);sha=hashlib.sha256(data).hexdigest();TEXTURES[sha]=data;asset['tread_url']='/texture/'+sha
  else:asset.update(palette(*binaries,f,kind))
  assets[f['fragment_id']]=asset
  instances.append(dict(instance_id=f['fragment_id'],fragment_id=fid,source_id=source,type=kind,compose={k:f[k] for k in ('position','scale','rotation','base_size','layer_order')},translate=node,name=f['authored']['name']))
 if not instances:raise ValueError('No supported confirmed Compose instances for this film')
 first=next(iter(assets.values()));source_bytes=MEDIA[first['hashes']['source']][0]
 result=dict(schema='cinematic-world-input/1',world=world,film=config['film'],project_id=document['project_id'],revision=document['revision'],input_sha256=key[1],instances=instances,assets=assets,surfaces=surface_samples(source_bytes),connections=(state.get('montage') or {}).get('connections',[]),saved_supports=state.get('translation',{}).get('assembly',{}),warnings=warnings,policy=dict(upper_gallery=True,minimum_clear_width=1.4),rights='Existing local coursework sources; source licenses do not authorize public redistribution')
 CACHE[key]=result;return result

SHARED={'/controller.mjs':BENCH/'controller.mjs','/benchmark.css':BENCH/'style.css','/shared/navigation.mjs':ROOT/'01_Project_Code/hybrid_shell/static/translate/navigation.mjs','/shared/semantic.mjs':ROOT/'01_Project_Code/hybrid_shell/static/translate/semantic.mjs','/shared/chair-benchmark.mjs':ROOT/'10_Experiments/Semantic_Voxel_Chair/chair.mjs','/shared/geometry.mjs':ROOT/'01_Project_Code/hybrid_shell/static/translate/geometry.mjs','/reference-world/world.mjs':WORLD/'world.mjs','/vendor/three.module.js':WORLD/'vendor/three.module.js','/vendor/three.core.min.js':WORLD/'vendor/three.core.min.js'}
class Handler(BaseHTTPRequestHandler):
 def send(self,data,mime='application/json',status=200):
  self.send_response(status);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(data)
 def do_GET(self):
  parsed=urlparse(self.path);path=parsed.path
  try:
   if path=='/api/world':return self.send(json.dumps(bundle(parse_qs(parsed.query).get('world',['belle'])[0])).encode())
   if path.startswith('/media/'):
    data,mime=MEDIA[path.split('/')[-1]];return self.send(data,mime)
   if path.startswith('/texture/'):return self.send(TEXTURES[path.split('/')[-1]],'image/png')
   if path in SHARED:
    p=SHARED[path];return self.send(p.read_bytes(),'text/css' if p.suffix=='.css' else 'text/javascript')
   if path in ('/','/app.js','/assembly.mjs','/route-checks.mjs'):
    p=HERE/('index.html' if path=='/' else path[1:]);return self.send(p.read_bytes(),'text/html' if path=='/' else 'text/javascript')
   return self.send(b'{"error":"Not found"}',status=404)
  except (ValueError,KeyError,FileNotFoundError) as e:return self.send(json.dumps({'error':str(e)}).encode(),status=400)
if __name__=='__main__':
 print('Reusable Cinematic Worlds: http://127.0.0.1:8897/',flush=True);ThreadingHTTPServer(('127.0.0.1',8897),Handler).serve_forever()
