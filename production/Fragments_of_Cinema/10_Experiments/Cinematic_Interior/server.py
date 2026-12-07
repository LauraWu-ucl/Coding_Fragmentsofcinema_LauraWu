"""单片电影室内游戏实验；只读既有素材、生成器与导航，不访问或改写生产项目。"""
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlparse
from io import BytesIO
from functools import lru_cache
import sys,json,hashlib
from PIL import Image,ImageEnhance
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'01_Project_Code/hybrid_shell'))
from semantic_colors import palette
DOCUMENT=json.loads((ROOT/'05_Exports/Hybrid_Projects/fe711490-61ad-4a69-b0d9-0ce6b6ce236d/project.json').read_text())
CONFIG=json.loads((ROOT/'project_config.json').read_text())
WORLD=Path(CONFIG['prototypes']['single_world'])/'dist'
IDS={'chair':'sam:1d88a14d-0212-46a5-8a2f-7bcd52594e3f','cabinet':'sam:a26a63e5-898c-46cb-b752-3252e57d6cd6'}
ASSETS={}
# 使用审核记录中的原图、完整掩膜与透明切片，逐项核验哈希。
for kind,fid in IDS.items():
 f=DOCUMENT['state']['extraction']['fragments'][fid];run=ROOT/'04_Model_Assets/Panoramas_400/SAM_Extraction'/f['run_id'];index=f['candidate_index']
 paths=[Path(f['source_image_reference']['image_path']),run/f'{index}-mask.png',run/f'{index}-cutout.png'];expected=[f['source_sha256'],f['mask']['mask_sha256'],f['mask']['cutout_sha256']]
 data=[p.read_bytes() for p in paths]
 if any(hashlib.sha256(value).hexdigest()!=sha for value,sha in zip(data,expected)):raise ValueError('Verified source changed: '+fid)
 montage=next(v for v in DOCUMENT['state']['montage']['fragments'] if v['authored']['attributes'].get('library_fragment_id',v['fragment_id'])==fid)
 ASSETS[kind]=dict(fragment=f,montage=montage,data=data)
@lru_cache(maxsize=1)
def bundle():
 result={}
 for kind,item in ASSETS.items():result[kind]=dict(palette(*item['data'],item['montage'],kind),fragment_id=IDS[kind],source_id=item['fragment']['source_id'])
 return dict(film='BELLE DE JOUR',assets=result,geometry_origin='Authored interconnected rooms and gallery; approved semantic furniture and 7875 stair method',rights='Existing local educational research sources; no publication license implied')
# 建筑表面贴片是人工选取的电影画面区域，不把它们描述成独立 SAM 建筑检测。
REGIONS={'wall':(.58,.14,.65,.34),'plaster':(.508,.06,.525,.35),'wood':(.79,.47,.81,.59),'floor':(.535,.82,.575,.96)}
@lru_cache(maxsize=4)
def texture(kind):
 image=Image.open(BytesIO(ASSETS['chair']['data'][0])).convert('RGB');w,h=image.size;b=REGIONS[kind];image=image.crop(tuple(int(v*(w if i%2==0 else h)) for i,v in enumerate(b))).resize((32,32),Image.Resampling.NEAREST);# 原画面已带暗光；建筑贴片做曝光补偿用于重新照明，家具仍保留精确原 RGB。
 image=ImageEnhance.Brightness(image).enhance({'plaster':1.9,'floor':1.45,'wall':1.12,'wood':1.2}[kind]);out=BytesIO();image.save(out,'PNG');return out.getvalue()
STATIC={'/':'index.html','/app.js':'app.js','/layout.mjs':'layout.mjs','/controller.mjs':'controller.mjs','/style.css':'style.css'}
SHARED={'/shared/navigation.mjs':ROOT/'01_Project_Code/hybrid_shell/static/translate/navigation.mjs','/shared/semantic.mjs':ROOT/'01_Project_Code/hybrid_shell/static/translate/semantic.mjs','/shared/chair-benchmark.mjs':ROOT/'10_Experiments/Semantic_Voxel_Chair/chair.mjs','/shared/geometry.mjs':ROOT/'01_Project_Code/hybrid_shell/static/translate/geometry.mjs','/reference-world/world.mjs':WORLD/'world.mjs','/vendor/three.module.js':WORLD/'vendor/three.module.js','/vendor/three.core.min.js':WORLD/'vendor/three.core.min.js'}
class Handler(BaseHTTPRequestHandler):
 def send(self,body,mime='application/json',status=200):
  self.send_response(status);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(body)
 def do_GET(self):
  path=urlparse(self.path).path
  try:
   if path=='/api/source':return self.send(json.dumps(bundle()).encode())
   if path=='/source.jpg':return self.send(ASSETS['chair']['data'][0],'image/jpeg')
   if path in ('/chair.png','/cabinet.png'):return self.send(ASSETS[path[1:-4]]['data'][2],'image/png')
   if path.startswith('/texture/') and path.rsplit('/',1)[-1] in REGIONS:return self.send(texture(path.rsplit('/',1)[-1]),'image/png')
   if path in SHARED:return self.send(SHARED[path].read_bytes(),'text/javascript')
   if path in STATIC:
    p=HERE/STATIC[path];return self.send(p.read_bytes(),'text/html' if p.suffix=='.html' else 'text/css' if p.suffix=='.css' else 'text/javascript')
   return self.send(b'{"error":"Not found"}',status=404)
  except (ValueError,FileNotFoundError,KeyError) as e:return self.send(json.dumps({'error':str(e)}).encode(),status=400)
if __name__=='__main__':
 print('Belle de Jour · Cinematic Interior: http://127.0.0.1:8896/',flush=True)
 ThreadingHTTPServer(('127.0.0.1',8896),Handler).serve_forever()
