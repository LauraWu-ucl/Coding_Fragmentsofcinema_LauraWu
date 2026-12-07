"""独立只读实验：真实 SAM 前景像素生成体素，不修改原图或现有应用。"""
from pathlib import Path
from functools import lru_cache
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlparse,parse_qs
from io import BytesIO
import hashlib,json
import numpy as np
from PIL import Image,ImageOps

HERE=Path(__file__).resolve().parent
PROJECT=HERE.parents[1]
DOCUMENT=PROJECT/'05_Exports/Hybrid_Projects/fe711490-61ad-4a69-b0d9-0ce6b6ce236d/project.json'
FRAGMENT_ID='sam:1d88a14d-0212-46a5-8a2f-7bcd52594e3f'
FRAGMENT=json.loads(DOCUMENT.read_text())['state']['extraction']['fragments'][FRAGMENT_ID]
SOURCE=Path(FRAGMENT['source_image_reference']['image_path'])
RUN=PROJECT/'04_Model_Assets/Panoramas_400/SAM_Extraction'/FRAGMENT['run_id']
MASK=RUN/f"{FRAGMENT['candidate_index']}-mask.png"
CUTOUT=RUN/f"{FRAGMENT['candidate_index']}-cutout.png"
for path,expected in [(SOURCE,FRAGMENT['source_sha256']),(MASK,FRAGMENT['mask']['mask_sha256']),(CUTOUT,FRAGMENT['mask']['cutout_sha256'])]:
    if hashlib.sha256(path.read_bytes()).hexdigest()!=expected:raise ValueError('Verified source asset changed: '+path.name)
# 从全幅原图和真实掩膜重新取像素，并与已保存的透明切片逐像素核对。
x0,y0,x1,y1=FRAGMENT['mask']['crop_bbox']
RGB=np.asarray(ImageOps.exif_transpose(Image.open(SOURCE)).convert('RGB'))[y0:y1,x0:x1]
ALPHA=np.asarray(Image.open(MASK).convert('L'))[y0:y1,x0:x1]>=128
saved=np.asarray(Image.open(CUTOUT).convert('RGBA'))
if not np.array_equal(saved[:,:,:3],RGB) or not np.array_equal(saved[:,:,3],ALPHA*255):raise ValueError('Cutout pixels or alpha differ from original evidence')
VENDOR=Path(json.loads((PROJECT/'project_config.json').read_text())['prototypes']['single_world'])/'dist/vendor'
RESOLUTIONS=(16,24,32,48,64)

@lru_cache(maxsize=5)
def voxel_grid(resolution):
    if resolution not in RESOLUTIONS:raise ValueError('Unsupported resolution')
    h,w=ALPHA.shape;block=int(np.ceil(max(w,h)/resolution));cells=[];projection=np.zeros_like(ALPHA)
    for y in range(0,h,block):
        for x in range(0,w,block):
            mask=ALPHA[y:min(h,y+block),x:min(w,x+block)]
            # 大部分属于前景的格子才生成；透明背景格绝不产生几何。
            if mask.mean()<.5:continue
            ys,xs=np.where(mask)
            i=np.argmin((xs-(mask.shape[1]-1)/2)**2+(ys-(mask.shape[0]-1)/2)**2)
            sx,sy=int(x+xs[i]),int(y+ys[i])
            cells.append(dict(x=x,y=y,w=mask.shape[1],h=mask.shape[0],rgb=RGB[sy,sx].tolist(),sample=[sx+x0,sy+y0]))
            projection[y:y+mask.shape[0],x:x+mask.shape[1]]=True
    overlap=float((projection&ALPHA).sum()/(projection|ALPHA).sum())
    return dict(resolution=resolution,block=block,width=w,height=h,cells=cells,silhouette_iou=overlap,
        fragment_id=FRAGMENT_ID,source_id=FRAGMENT['source_id'],film=FRAGMENT['source_provenance']['film_title'],
        source_sha256=FRAGMENT['source_sha256'],mask_sha256=FRAGMENT['mask']['mask_sha256'],
        sampling='Nearest masked source pixel; no colour averaging',depth_origin='Authored constant extrusion, not recovered depth')

class Handler(BaseHTTPRequestHandler):
    def send(self,body,mime='application/json',status=200):
        self.send_response(status);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(body)
    def do_GET(self):
        parsed=urlparse(self.path);path=parsed.path
        try:
            if path=='/api/voxels':return self.send(json.dumps(voxel_grid(int(parse_qs(parsed.query).get('resolution',['32'])[0]))).encode())
            # 路径白名单只暴露该实验和已核实切片，不发布整个项目目录。
            if path=='/cutout.png':return self.send(CUTOUT.read_bytes(),'image/png')
            if path in ('/vendor/three.module.js','/vendor/three.core.min.js'):
                return self.send((VENDOR/path.rsplit('/',1)[1]).read_bytes(),'text/javascript')
            if path in ('/','/app.js'):
                return self.send((HERE/('index.html' if path=='/' else 'app.js')).read_bytes(),'text/html' if path=='/' else 'text/javascript')
            self.send(b'{"error":"Not found"}',status=404)
        except (ValueError,KeyError,FileNotFoundError) as e:self.send(json.dumps({'error':str(e)}).encode(),status=400)

if __name__=='__main__':
    print('Voxel Fragment experiment: http://127.0.0.1:8894/',flush=True)
    ThreadingHTTPServer(('127.0.0.1',8894),Handler).serve_forever()
