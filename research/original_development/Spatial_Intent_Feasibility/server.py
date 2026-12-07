"""隔离提案服务：只读生产数据，推理结果仅保存到本实验目录。"""
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
from urllib.request import urlopen
from urllib.error import HTTPError
import json,hashlib,threading,uuid,datetime
import prototype as p
HERE=Path(__file__).resolve().parent
BUSY=threading.Lock()
class Handler(BaseHTTPRequestHandler):
    def send(self,data,kind='application/json',status=200):
        self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(data)
    def do_GET(self):
        path=self.path.split('?')[0]
        if path in ['/', '/app.mjs','/results.json']:
            file=HERE/({'/':'index.html','/app.mjs':'app.mjs','/results.json':'results.json'}[path]);data=file.read_bytes();kind='text/html' if path=='/' else 'text/javascript' if path.endswith('mjs') else 'application/json'
        elif path.startswith(('/world/','/shared/','/vendor/','/reference-world/')) and '..' not in path:
            try:
                with urlopen('http://127.0.0.1:8890'+self.path,timeout=120) as r:data=r.read();kind=r.headers.get('Content-Type','application/octet-stream')
            except HTTPError as e:self.send_error(e.code);return
        else:self.send_error(404);return
        self.send(data,kind)
    def do_POST(self):
        # 禁止跨站调用；没有任意路径、模型或生产保存入口。
        if self.path!='/api/generate' or self.headers.get('Origin') not in (None,'http://127.0.0.1:8899','http://localhost:8899'):self.send_error(403);return
        if not BUSY.acquire(False):self.send(b'{"error":"A proposal is already running"}',status=409);return
        request_id=str(uuid.uuid4());intent=''
        try:
            length=int(self.headers.get('Content-Length',0))
            if not 0<length<12000:raise ValueError('Invalid request size')
            body=json.loads(self.rfile.read(length));intent=body.get('intent','').strip()
            if set(body)!={'canvas_id','intent'} or not 5<=len(intent)<=3000:raise ValueError('Enter a spatial intention of 5–3000 characters')
            original=p.PROJECT.read_bytes();doc=json.loads(original);canvas=next((c for c in doc['state']['canvases'] if c['canvas_id']==body['canvas_id']),None)
            if canvas is None:raise ValueError('Unknown canvas')
            ctx=p.context(canvas,intent);meaning,inference=p.interpret(ctx,'qwen3:4b',fresh=True)
            if inference['remaining_semantic_errors']:raise ValueError(str(inference['remaining_semantic_errors']))
            candidate=p.proposal(canvas,meaning)
            if candidate['checks']['edit_validation']['errors']:raise ValueError('Proposal rejected: '+str(candidate['checks']['edit_validation']['errors']))
            source=p.get('/connected/api/input?project='+doc['project_id']+'&canvas='+canvas['canvas_id'])
            if original!=p.PROJECT.read_bytes() or source['architectural_assembly']['geometry_hash']!=canvas['state']['translation']['architectural_assembly']['geometry_hash']:raise ValueError('Production changed during inference; generate again from the latest saved canvas')
            record=dict(request_id=request_id,submitted_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),source_revision=doc['revision'],source_hash=hashlib.sha256(original).hexdigest(),title=canvas['title'],context=ctx,meaning=meaning,interpreter=inference,input=source,before=canvas['state']['translation']['architectural_assembly'],proposal=candidate)
            # 审计记录只落本地实验目录，不覆盖任何生产项目。
            history=HERE/'requests';history.mkdir(exist_ok=True);(history/(record['request_id']+'.json')).write_text(json.dumps(record,indent=2));data=json.loads((HERE/'results.json').read_text());data['results']=[record if r['context']['canvas_id']==canvas['canvas_id'] else r for r in data['results']];data.update(source_revision=doc['revision'],source_hash=record['source_hash']);(HERE/'results.json').write_text(json.dumps(data,indent=2));self.send(json.dumps(record).encode())
        except Exception as e:
            # 失败也保存真实请求与已有推理证据，不把旧提案当成本次成功输出。
            failed=HERE/'failed_requests';failed.mkdir(exist_ok=True);(failed/(request_id+'.json')).write_text(json.dumps({'request_id':request_id,'submitted_prompt':intent,'error':str(e),'inference':locals().get('inference'),'meaning':locals().get('meaning')},indent=2));self.send(json.dumps({'error':str(e),'request_id':request_id,'submitted_prompt':intent}).encode(),status=422)
        finally:BUSY.release()
    def log_message(self,*args):pass
if __name__=='__main__':
    print('Isolated preview http://127.0.0.1:8899/',flush=True);ThreadingHTTPServer(('127.0.0.1',8899),Handler).serve_forever()
