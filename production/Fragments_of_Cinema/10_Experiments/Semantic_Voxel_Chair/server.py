"""单椅语义参数实验：只读复用 8894 的审核来源、SAM 掩膜和原始像素。"""
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlparse
from functools import lru_cache
import importlib.util,json
import numpy as np
HERE=Path(__file__).resolve().parent
# 导入只读来源适配器，不启动或改写 8894 服务。
spec=importlib.util.spec_from_file_location('verified_voxel_source',HERE.parent/'Voxel_Fragment/server.py')
source=importlib.util.module_from_spec(spec);spec.loader.exec_module(source)
# 这些区域是人工指定的颜色对应关系，不是新增的语义分割或 AI 检测。
REGIONS={
 'seat_shell':(.15,.73,.84,.94),'seat_cushion':(.20,.66,.80,.84),
 'backrest':(.19,.12,.59,.63),
 'left_wing':(.04,.06,.23,.61),'right_wing':(.50,.06,.70,.59),
 'left_armrest':(.06,.49,.34,.77),'right_armrest':(.65,.44,.94,.76),
 'leg_front_left':(.06,.83,.22,1),'leg_front_right':(.75,.85,.99,1),
 'leg_back_left':(.06,.83,.22,1),'leg_back_right':(.75,.85,.99,1)}

@lru_cache(maxsize=1)
def palettes():
    h,w=source.ALPHA.shape;result={};size=24
    for part,region in REGIONS.items():
        x0,y0,x1,y1=[int(v*(w if i%2==0 else h)) for i,v in enumerate(region)]
        ys,xs=np.where(source.ALPHA[y0:y1,x0:x1]);xs+=x0;ys+=y0
        if not len(xs):raise ValueError('No foreground pixels in authored region '+part)
        colors=[];samples=[]
        # 每个颜色样本都取自对应区域内部真实前景像素，不插值、不平均、不取背景。
        for v in range(size):
            for u in range(size):
                x=x0+(u+.5)*(x1-x0)/size;y=y0+(v+.5)*(y1-y0)/size
                index=int(np.argmin((xs-x)**2+(ys-y)**2));sx,sy=int(xs[index]),int(ys[index])
                colors.append(source.RGB[sy,sx].tolist());samples.append([sx+source.x0,sy+source.y0])
        result[part]=dict(size=size,region=list(region),rgb=colors,source_pixels=samples)
    return dict(palettes=result,fragment_id=source.FRAGMENT_ID,source_id=source.FRAGMENT['source_id'],
        film='BELLE DE JOUR',mask_sha256=source.FRAGMENT['mask']['mask_sha256'],
        geometry_origin='Authored chair anatomy; not recovered geometry',color_origin='Manually mapped regions; exact original masked RGB samples')

class Handler(BaseHTTPRequestHandler):
    def send(self,body,mime='application/json',status=200):
        self.send_response(status);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(body)
    def do_GET(self):
        path=urlparse(self.path).path
        try:
            if path=='/api/palettes':return self.send(json.dumps(palettes()).encode())
            if path=='/cutout.png':return self.send(source.CUTOUT.read_bytes(),'image/png')
            if path in ('/vendor/three.module.js','/vendor/three.core.min.js'):return self.send((source.VENDOR/path.rsplit('/',1)[1]).read_bytes(),'text/javascript')
            if path in ('/','/app.js','/chair.mjs'):
                return self.send((HERE/('index.html' if path=='/' else path[1:])).read_bytes(),'text/html' if path=='/' else 'text/javascript')
            self.send(b'{"error":"Not found"}',status=404)
        except (ValueError,FileNotFoundError) as e:self.send(json.dumps({'error':str(e)}).encode(),status=400)
if __name__=='__main__':
    print('Semantic voxel chair: http://127.0.0.1:8895/',flush=True)
    ThreadingHTTPServer(('127.0.0.1',8895),Handler).serve_forever()
