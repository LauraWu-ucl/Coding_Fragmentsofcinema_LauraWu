"""隔离的只读视觉预览，不调用或修改生产接口、项目文件和媒体。"""
import json,mimetypes,sys
from pathlib import Path
from urllib.parse import urlparse,unquote
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parents[0]))
from project_data import ProjectData
DATA=ProjectData()
STUDIO=ROOT.parents[1]/'09_Editable_Montage_Studio'
CATALOG=json.loads((STUDIO/'fixtures/catalog.json').read_text())
ASSETS={asset['url']:(STUDIO/asset['url'].lstrip('/')).resolve() for f in CATALOG for asset in f['assets'].values() if asset}

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path=unquote(urlparse(self.path).path)
        try:
            if path=='/fragments.json':return self.send(json.dumps(CATALOG).encode(),'application/json')
            if path=='/model.js':return self.send((STUDIO/'integration/static/model.js').read_bytes(),'text/javascript')
            if path in ASSETS:
                p=ASSETS[path]
                return self.send(p.read_bytes(),mimetypes.guess_type(p)[0] or 'application/octet-stream')
            if path=='/scenes.json':
                # 只提供原始字段和稳定 ID，不创造识别标签或推理结果。
                rows=[dict(id=r['record_id'],title=r['film_title'],places=r.get('place_labels') or [],source=r['source_url'],rights=r['rights_status'],size=[DATA.media[r['record_id']]['width'],DATA.media[r['record_id']]['height']]) for r in DATA.records.values()]
                return self.send(json.dumps(rows).encode(),'application/json')
            if path.startswith('/media/'):
                p=Path(DATA.record(path[7:])['media']['image_path'])
                return self.send(p.read_bytes(),mimetypes.guess_type(p)[0] or 'image/jpeg')
            files={'/':'index.html','/app.js':'app.js','/style.css':'style.css'}
            if path not in files:return self.send(b'Not found','text/plain',404)
            p=ROOT/'static'/files[path]
            self.send(p.read_bytes(),mimetypes.guess_type(p)[0] or 'text/plain')
        except (ValueError,KeyError,FileNotFoundError):self.send(b'Media unavailable','text/plain',404)
    def do_POST(self):self.send(b'Read-only design preview','text/plain',405)
    def send(self,data,mime,status=200):
        self.send_response(status);self.send_header('Content-Type',mime+'; charset=utf-8' if mime.startswith('text/') else mime)
        self.send_header('Content-Length',str(len(data)));self.send_header('X-Content-Type-Options','nosniff');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(data)
if __name__=='__main__':
    print('Refined Cinematic Minimal: http://127.0.0.1:8893/',flush=True)
    ThreadingHTTPServer(('127.0.0.1',8893),Handler).serve_forever()
