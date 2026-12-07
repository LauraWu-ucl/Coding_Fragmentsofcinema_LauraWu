"""独立的只读项目适配与多空间配置服务；8890 和单空间运行时保持原样。"""
from pathlib import Path
from copy import deepcopy
from threading import RLock
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlparse,parse_qs
from http.cookies import SimpleCookie
import sys,json,secrets,uuid,argparse
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1];sys.path.insert(0,str(ROOT/'01_Project_Code/hybrid_shell'))
import canvas_state
from world_service import WorldService,approved
from assembly_config import ConfigStore,plan,digest,straight_placement
from corridor_store import CorridorStore
CORRIDORS=CorridorStore(ROOT/'05_Exports/Multi_Space_Assemblies/connections')
CONFIGS=ConfigStore(ROOT/'05_Exports/Multi_Space_Assemblies');LOCK=RLock();SESSIONS=set();VIEWS={}
def read(pid):
    if str(uuid.UUID(pid))!=pid:raise ValueError('Invalid project ID')
    return json.loads((ROOT/'05_Exports/Hybrid_Projects'/pid/'project.json').read_text())
class View:
    def __init__(self,cid):self.cid=cid
    def read(self,pid):
        doc=deepcopy(read(pid));s=doc['state']
        if not canvas_state.enabled(s) or self.cid not in [c['canvas_id'] for c in s['canvases']]:raise ValueError('Choose a saved spatial canvas')
        s['active_canvas_id']=self.cid;canvas_state.project(s);return doc
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,value,mime='application/json',status=200):
        data=json.dumps(value).encode() if mime=='application/json' else value
        self.send_response(status);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store')
        if getattr(self,'cookie',None):self.send_header('Set-Cookie','assembly_session='+self.cookie+'; HttpOnly; SameSite=Strict; Path=/')
        self.end_headers();self.wfile.write(data)
    def do_GET(self):
        try:
            path=urlparse(self.path).path;q=parse_qs(urlparse(self.path).query)
            if path=='/api/session':
                self.cookie=secrets.token_urlsafe(32);SESSIONS.add(self.cookie);return self.send({'ready':True})
            if path=='/api/projects':
                return self.send([dict(project_id=d['project_id'],title=d['state']['title']) for p in (ROOT/'05_Exports/Hybrid_Projects').glob('*/project.json') for d in [json.loads(p.read_text())] if canvas_state.enabled(d['state'])])
            if path=='/api/project':
                d=read(q['project'][0]);return self.send(dict(project_id=d['project_id'],revision=d['revision'],title=d['state']['title'],canvases=[dict(canvas_id=c['canvas_id'],title=c['title'],geometry_hash=c['state'].get('translation',{}).get('architectural_assembly',{}).get('geometry_hash')) for c in d['state'].get('canvases',[])]))
            if path=='/api/input':
                pid,cid=q['project'][0],q['canvas'][0];key=(pid,cid)
                with LOCK:
                    service=VIEWS.setdefault(key,WorldService(View(cid)));return self.send(service.input(pid))
            if path=='/api/corridors':
                layer=CORRIDORS.read(q['id'][0]);configuration=json.loads(CONFIGS.path(layer['configuration_id']).read_text())
                if layer['configuration_hash']!=digest(configuration):raise ValueError('Connection layer is stale; regenerate against the saved configuration')
                d=read(configuration['project_id'])
                for space in configuration['spaces']:
                    canvas=next(c for c in d['state']['canvases'] if c['canvas_id']==space['canvas_id'])
                    if canvas['state']['translation']['architectural_assembly']['geometry_hash']!=space['geometry_hash']:raise ValueError('Source assembly changed; connection layer is stale')
                return self.send(layer)
            if path=='/api/configuration':return self.send(json.loads(CONFIGS.path(q['id'][0]).read_text()))
            if path.startswith(('/world/media/','/world/texture/')):
                data,mime=WorldService(None).binary(path);return self.send(data,mime)
            if path in ('/','/app.js','/corridors.mjs','/playable.mjs'):

                return self.send((HERE/('index.html' if path=='/' else path[1:])).read_bytes(),'text/html' if path=='/' else 'text/javascript')
            engine=approved()
            if path in engine.SHARED:
                p=engine.SHARED[path];return self.send(p.read_bytes(),'text/javascript')
            # 仅隔离服务公开既有寻路函数；生产共享模块保持原样。
            if path=='/world/shared-scene.mjs':return self.send((ROOT/'01_Project_Code/hybrid_shell/static/world/shared-scene.mjs').read_bytes()+b'\nexport {path as findSupportedPath};','text/javascript')
            return self.send({'error':'Unknown resource'},status=404)
        except Exception as e:self.send({'error':str(e)},status=400)
    def do_POST(self):
        try:
            cookie=SimpleCookie(self.headers.get('Cookie',''));token=cookie.get('assembly_session')
            if not token or token.value not in SESSIONS or self.headers.get('Origin')!='http://127.0.0.1:'+str(self.server.server_port):raise ValueError('Open this local preview to authorize configuration writes')
            if self.path not in ('/api/assemble','/api/corridors'):raise ValueError('Unknown operation')
            size=int(self.headers.get('Content-Length',0))
            if not 0<size<=16*1024*1024:raise ValueError('Invalid configuration payload')
            payload=json.loads(self.rfile.read(size))
            with LOCK:
                if self.path=='/api/corridors':
                    configuration=json.loads(CONFIGS.path(payload['configuration_id']).read_text());d=read(configuration['project_id'])
                    result=CORRIDORS.save(payload,configuration,d);return self.send(result)
                d=read(payload['project_id'])
                if d['revision']!=payload['project_revision']:raise ValueError('Project changed; reload the saved canvases')
                value=plan(d,payload['ordered'],payload['gap'])
                # 新布局保存为独立配置，已接受的旧连接层仍可还原。
                if payload.get('straight_placement'):value=straight_placement(value,payload['straight_placement'],payload['gap'])
                result=CONFIGS.save(value,payload.get('configuration_id'),payload.get('revision'));self.send(result)
        except Exception as e:self.send({'error':str(e)},status=400)
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--port',type=int,default=8898);args=parser.parse_args();print('Assembly preview: http://127.0.0.1:'+str(args.port),flush=True);ThreadingHTTPServer(('127.0.0.1',args.port),Handler).serve_forever()
