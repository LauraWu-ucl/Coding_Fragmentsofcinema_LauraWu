"""混合工作流导航壳；复用既有服务，通过 JSON 和文件化项目连接各阶段。"""
import argparse
# 由实际服务进程验证 Desktop 写权限，避免只读服务被误报为可保存。
from persistence_access import verify_project_access, verify_workflow_access, engine_build
# 组装预览沿用本地授权与项目修订检查，不写入用户项目。
from copy import deepcopy
import assembly,translation,canvas_state
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
import mimetypes
import secrets
import hashlib
from texture_patch import patch
# 语义颜色重用真实来源验证，与规则生成分开缓存。
from semantic_colors import palette as semantic_palette
SEMANTIC_COLORS={}
# 仅缓存同一真实来源/蒙版组合，不复制或改写源图。
PATCHES={}
from http.cookies import SimpleCookie
from pathlib import Path
import sys
from urllib.error import HTTPError,URLError
from urllib.parse import urlparse,unquote,parse_qs
from urllib.request import Request,urlopen

ROOT=Path(__file__).resolve().parent
PROJECT=ROOT.parents[1]
sys.path.insert(0,str(PROJECT/"01_Project_Code"))
from project_data import ProjectData
from state import ProjectStore,RevisionConflict
from studio_sessions import StudioSessions
# 世界适配只读取当前项目，批准的生成器和控制器继续保持只读。
from world_service import WorldService
from module_proxy import proxy_request
# 真实交互提取复用既有模型，并使用独立分析缓存。
from sam_extraction import ExtractionService

DATA=ProjectData()
CONFIG=DATA.config
STUDIO_URL="http://127.0.0.1:"+str(CONFIG["prototypes"]["montage_port"])
ARCHIVE_URL="http://127.0.0.1:"+str(CONFIG["archive"]["port"])
WORLD=Path(CONFIG["prototypes"]["single_world"])/"dist"

def studio_request(path,payload):
    request=Request(STUDIO_URL+path,data=json.dumps(payload).encode(),headers={"Content-Type":"application/json"})
    try:
        with urlopen(request,timeout=60) as response:
            return json.load(response)
    except HTTPError as error:
        try:
            message=json.load(error).get("error","Studio operation failed")
        except (ValueError,AttributeError):
            message="Studio operation failed"
        raise ValueError(message) from error
    except URLError as error:
        raise ValueError("Montage Studio is unavailable. Start it on "+STUDIO_URL) from error

STORE=ProjectStore(PROJECT/CONFIG.get("hybrid",{}).get("project_root","05_Exports/Hybrid_Projects"),DATA,studio_request)

EXTRACTION=ExtractionService(DATA,PROJECT/"04_Model_Assets/Panoramas_400/SAM_Extraction")
STORE.extraction=EXTRACTION
SESSIONS=StudioSessions(STORE)
WORLDS=WorldService(STORE)
from connected_worlds import ConnectedWorlds
CONNECTED=ConnectedWorlds(STORE,PROJECT/"05_Exports/Connected_Worlds")
# 可选推理服务只在显式生成时访问本地模型，普通五阶段启动不依赖 Ollama。
from spatial_intent import SpatialIntentService
INTENTS=SpatialIntentService(STORE,WORLDS)
STORE.spatial_intent=INTENTS
# 角色是可选服务；检索/模型失败不会参与普通建筑输入的加载。
from characters.service import CharacterService,json_view
CHARACTERS=CharacterService(STORE,CONNECTED,EXTRACTION,PROJECT)
LOCAL_SESSIONS=set()
# 运行进程的代码版本固定到本次启动，静态资源刷新不会伪装成后端重载。
ENGINE_BUILD=engine_build()

class Handler(BaseHTTPRequestHandler):
    def send(self,data,mime="application/json",status=200,download=None,extra=None):
        self.send_response(status)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        if getattr(self,"new_cookie",None):
            self.send_header("Set-Cookie","hybrid_session="+self.new_cookie+"; HttpOnly; SameSite=Strict; Path=/")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Content-Type-Options","nosniff")
        if extra:
            for key,value in extra.items():self.send_header(key,value)
        if mime.startswith('text/html') and not (extra and extra.get('Content-Security-Policy')):
            self.send_header('Content-Security-Policy',"frame-ancestors 'self'")
        if download:
            self.send_header("Content-Disposition",'attachment; filename="'+download+'"')
        self.end_headers()
        self.wfile.write(data)

    def json(self,value,status=200):
        return self.send(json.dumps(value,ensure_ascii=False).encode(),status=status)

    def module(self,method='GET',body=None):
        parsed=urlparse(self.path)
        for name,origin in [('archive',ARCHIVE_URL),('studio',STUDIO_URL)]:
            if parsed.path.startswith('/'+name+'/'):
                path=parsed.path[len(name)+1:]+('?' + parsed.query if parsed.query else '')
                data,mime,status,extra=proxy_request(name,origin,path,method,body,self.headers.get('Range'))
                return self.send(data,mime,status,extra=extra)
        return self.json({'error':'Unknown module'},404)

    def local_host(self):
        return self.headers.get('Host') in ('127.0.0.1:'+str(self.server.server_port),'localhost:'+str(self.server.server_port))

    def do_GET(self):
        if not self.local_host():
            return self.json({'error':'Local host required'},403)
        path=unquote(urlparse(self.path).path)
        try:
            if path.startswith('/characters/'):
                sub=path[len('/characters'):];q=parse_qs(urlparse(self.path).query)
                if sub.startswith('/api/'):return self.json(json_view(CHARACTERS.get(sub,q)))
                return self.send(*CHARACTERS.resource(sub))
            # B3 接口沿用主服务授权，连接层按项目隔离；无新增后台服务。
            if path.startswith('/connected/api/'):
                q=parse_qs(urlparse(self.path).query);pid=q.get('project',[''])[0]
                if path=='/connected/api/status':return self.json(CONNECTED.latest(pid))
                if path=='/connected/api/input':return self.json(CONNECTED.input(pid,q.get('canvas',[''])[0]))
                return self.json({'error':'Unknown connected operation'},404)
            if path.startswith('/connected/'):
                value=CONNECTED.static(path)
                if value:return self.send(*value)
                return self.json({'error':'Unknown connected resource'},404)
            if path=='/world/api/input':
                params=parse_qs(urlparse(self.path).query);revision=params.get('revision',[None])[0]
                if revision is not None and (not revision.isdigit() or len(revision)>12):raise ValueError('Invalid project revision')
                pid=params.get('project',[''])[0];cid=params.get('canvas',[''])[0]
                # 同一只读世界引擎按画布缓存，绝不从另一个活动空间借用对象或材质。
                world=CONNECTED.views.setdefault((pid,cid),WorldService(canvas_state.ReadView(STORE,cid))) if cid else WORLDS
                return self.json(world.input(pid,int(revision) if revision is not None else None))
            if path.startswith(('/world/media/','/world/texture/')):
                data,mime=WORLDS.binary(path);return self.send(data,mime)
            if path.startswith(('/world/','/shared/','/vendor/')):
                value=WORLDS.static(path)
                if value is None:return self.json({'error':'Unknown world resource'},404)
                data,mime=value;return self.send(data,mime)
            if path.startswith(('/archive/','/studio/')):
                return self.module()
            # Translate 只发布固定静态文件；Three.js 和楼梯算法直接引用原型只读资源。
            if path=="/translate/chair-benchmark.mjs":
                return self.send((PROJECT/"10_Experiments/Semantic_Voxel_Chair/chair.mjs").read_bytes(),"text/javascript")
            if path in ("/translate/","/translate/app.js","/translate/geometry.mjs","/translate/semantic.mjs","/translate/assembly.mjs","/translate/gizmo.mjs","/translate/navigation.mjs","/translate/explore.mjs","/translate/intent.mjs","/translate/intent.css"):
                name="index.html" if path=="/translate/" else path.rsplit('/',1)[1]
                return self.send((ROOT/"static/translate"/name).read_bytes(),"text/html" if name.endswith('.html') else "text/css" if name.endswith('.css') else "text/javascript")
            if path=="/workflow-embedded.css":
                return self.send((ROOT/'static/embedded.css').read_bytes(),'text/css')
            if path=="/cinematic-minimal.css":
                return self.send((PROJECT/"01_Project_Code/ui/cinematic-minimal.css").read_bytes(),"text/css")
            if path=="/project.schema.json":
                return self.send((ROOT/"project.schema.json").read_bytes())
            if path=="/api/films":
                # 只列电影身份和参考帧 ID，不读取模型、纹理或世界几何。
                films={}
                for source,record in DATA.records.items():
                    films.setdefault(record['film_id'],dict(film_id=record['film_id'],title=record['film_title'],source_id=source))
                return self.json(sorted(films.values(),key=lambda f:f['title'].casefold()))
            if path=="/api/projects":
                return self.json(STORE.list())
            if path=="/api/config":
                self.new_cookie=secrets.token_urlsafe(32)
                LOCAL_SESSIONS.add(self.new_cookie)
                return self.json(dict(engine_build=ENGINE_BUILD,architectural_schema="fragments-of-cinema.architecture/1",archive=ARCHIVE_URL,studio=STUDIO_URL,
                                      project_writable=verify_workflow_access(STORE.root,EXTRACTION.root),primary_records=len(DATA.records),reference_world=WORLD.exists(),embedded_archive="/archive/",embedded_studio="/studio/"))
            if path.startswith("/api/project/"):
                parts=path.strip("/").split("/")
                document=canvas_state.view(STORE.read(parts[2]),parse_qs(urlparse(self.path).query).get("canvas",[None])[0])
                if len(parts)==3:
                    return self.json(document)
                mode=parts[3]
                if mode=="selection-plan":
                    # 从已保存项目解析电影分配；客户端不能自行指定来源身份。
                    import film_worlds
                    return self.json(film_worlds.selection_plan(document['state'],STORE))
                if mode=="workflow":
                    import workflow
                    return self.json(workflow.assessment(document['state']))
                if mode=="semantic-colors":
                    identity='/'.join(parts[4:]);montage=document['state'].get('montage')
                    if not montage:raise ValueError('No composition')
                    fragment=next((f for f in montage['fragments'] if f['fragment_id']==identity and not f['deleted'] and f['assets'].get('mask')),None)
                    if fragment is None:raise ValueError('Choose a current-project confirmed instance')
                    rule=parse_qs(urlparse(self.path).query).get('rule',[''])[0]
                    from semantic_colors import REGIONS
                    if rule not in REGIONS:raise ValueError('Unsupported semantic rule')
                    key=tuple(fragment['assets'][role]['sha256'] for role in ('source','mask','cutout'))+(rule,)
                    if key not in SEMANTIC_COLORS:
                        # 既核对不可变来源，也在 Studio 重启后恢复只读媒体注册。
                        studio_request('/api/validate',montage)
                        binaries=[]
                        for role in ('source','mask','cutout'):
                            asset=fragment['assets'][role];url=asset['url']
                            if not url.startswith(('/fixtures/','/api/archive-image/','/api/derived/')) or '..' in url or '?' in url:raise ValueError('Invalid verified asset URL')
                            with urlopen(STUDIO_URL+url,timeout=30) as response:binary=response.read()
                            if hashlib.sha256(binary).hexdigest()!=asset['sha256']:raise ValueError('Source asset hash changed')
                            binaries.append(binary)
                        SEMANTIC_COLORS[key]=semantic_palette(*binaries,fragment,rule)
                    return self.json({**SEMANTIC_COLORS[key],'instance_id':identity,'source_id':fragment['source_scene_id'],'rule':rule})
                if mode=="texture":
                    identity='/'.join(parts[4:])
                    montage=document['state'].get('montage')
                    if not montage:raise ValueError('No composition')
                    fragment=next((f for f in montage['fragments'] if f['fragment_id']==identity and not f['deleted']),None)
                    if not fragment or not fragment['assets'].get('mask'):raise ValueError('Choose a current-project masked instance')
                    assets=fragment['assets'];key=(assets['source']['sha256'],assets['mask']['sha256'])
                    if key not in PATCHES:
                        data=[]
                        for role in ('source','mask'):
                            asset=assets[role];url=asset['url']
                            if not url.startswith(('/fixtures/','/api/archive-image/','/api/derived/')) or '..' in url or '?' in url:raise ValueError('Invalid verified asset URL')
                            with urlopen(STUDIO_URL+url,timeout=30) as response:binary=response.read()
                            if hashlib.sha256(binary).hexdigest()!=asset['sha256']:raise ValueError('Source or mask hash changed')
                            data.append(binary)
                        # 只有哈希相同的审核楼梯才沿用原型的已核实贴片坐标。
                        reference=json.loads((WORLD/'assets/source.json').read_text())
                        preferred=reference['texture_crop'] if key[1]==reference['mask_sha256'] else None
                        PATCHES[key]=patch(*data,preferred)
                    return self.send(PATCHES[key],'image/png')
                if mode=="export":
                    return self.send(json.dumps(document,ensure_ascii=False,indent=2).encode(),
                                     download="fragments-hybrid-project.json")
                if mode=="montage":
                    if document["state"]["montage"] is None:
                        raise ValueError("Compose or import a montage first")
                    return self.send(json.dumps(STORE.montage_export(document),ensure_ascii=False,indent=2).encode(),
                                     download="hybrid-project.montage.json")
                if mode=="selection":
                    ids=document["state"]["selection"]
                    if not ids:
                        raise ValueError("No archive scenes selected")
                    return self.send(json.dumps(dict(schema="fragments-of-cinema.selection",schema_version=1,
                        selected_record_ids=ids,source_sha256=DATA.index_sha256,
                        scenes=[DATA.record(identity) for identity in ids]),ensure_ascii=False,indent=2).encode(),
                        download="hybrid-selection.json")
                raise ValueError("Unknown project export")
            if path.startswith("/api/extraction/assets/"):
                # 只允许固定推理记录及资产名称，不接收磁盘路径。
                parts=path.split('/')
                if len(parts)!=7:raise ValueError("Invalid extraction asset URL")
                asset=EXTRACTION.asset(parts[4],parts[5],parts[6])
                return self.send(asset.read_bytes(),"image/png")
            if path.startswith("/media/"):
                identity=path[len("/media/"):]
                image=Path(DATA.record(identity)["media"]["image_path"])
                return self.send(image.read_bytes(),"image/jpeg")
            if path.startswith("/reference-world/"):
                relative=path[len("/reference-world/"):] or "index.html"
                file=(WORLD/relative).resolve()
                if not file.is_relative_to(WORLD.resolve()) or not file.is_file():
                    return self.json({"error":"Reference asset unavailable"},404)
                mime=mimetypes.guess_type(file)[0] or "application/octet-stream"
                if file.suffix in (".js",".mjs"):
                    mime="text/javascript"
                return self.send(file.read_bytes(),mime)
            files={"/":"index.html","/app.js":"app.js","/style.css":"style.css","/extraction.js":"extraction.js","/extraction.css":"extraction.css"}
            if path in files:
                file=ROOT/"static"/files[path]
                return self.send(file.read_bytes(),mimetypes.guess_type(file)[0] or "text/plain")
            return self.json({"error":"Not found"},404)
        except RevisionConflict as error:
            return self.json({'error':str(error)},409)
        except (ValueError,KeyError,FileNotFoundError,IndexError) as error:
            return self.json({"error":str(error)},400)

    def do_POST(self):
        if not self.local_host():
            return self.json({'error':'Local host required'},403)
        if self.headers.get("Origin") not in (None,"http://"+self.headers.get("Host","")):
            return self.json({"error":"Cross-origin request rejected"},403)
        try:
            size=int(self.headers.get("Content-Length","0"))
            if not 0<size<=32*1024*1024:
                raise ValueError("Invalid request size")
            payload=json.loads(self.rfile.read(size))
            if not isinstance(payload,dict):
                raise ValueError("Expected a JSON object")
            if self.path=="/api/studio/session":
                return self.json(SESSIONS.request(payload))
            cookie=SimpleCookie(self.headers.get("Cookie",""))
            if cookie.get("hybrid_session") is None or cookie["hybrid_session"].value not in LOCAL_SESSIONS:
                raise PermissionError("Open the Hybrid page to authorize this local session.")
            if self.path.startswith('/characters/api/'):
                try:return self.json(json_view(CHARACTERS.post(self.path[len('/characters'):],payload)))
                except RevisionConflict:raise
                except Exception as error:return self.json({'error':str(error)},400)
            if self.path.startswith(('/archive/','/studio/')):
                return self.module('POST',json.dumps(payload).encode())
            # 生成/丢弃只操作临时提案，批准仍走既有 /api/update。
            if self.path=="/api/spatial-intent/generate":return self.json(INTENTS.generate(payload))
            if self.path=="/api/spatial-intent/discard":return self.json(INTENTS.discard(payload))
            if self.path=="/connected/api/plan":return self.json(CONNECTED.propose(payload))
            if self.path=="/connected/api/save":return self.json(CONNECTED.save(payload))
            if self.path=="/api/assembly/preview":
                document=canvas_state.view(STORE.read(payload['project_id']),payload.get('canvas_id'))
                if document['revision']!=payload['revision']:raise RevisionConflict('Project changed. Save/reload before assembling.')
                state=deepcopy(document['state']);translation.prepare(state)
                edits=payload.get('edits',[])
                if not isinstance(edits,list) or len(edits)>400:raise ValueError('Invalid preview edits')
                for edit in edits:translation.edit(state,edit)
                if payload.get('assembly') is not None:assembly.apply(state,payload['assembly'])
                # 预览只在副本同步用户编辑，返回与保存状态同构的装配。
                from architectural_engine import sync
                return self.json(dict(canvas_id=canvas_state.identity(state,document['project_id']),revision=document['revision'],assembly=assembly.ensure(state),geometry=assembly.evaluate(state),architectural_assembly=sync(state)))
            if self.path=="/api/extraction/run":
                document=STORE.read(payload["project_id"])
                return self.json(EXTRACTION.run(document,payload))
            if self.path=="/api/studio/open":
                token=SESSIONS.open(payload["project_id"],payload["revision"])
                return self.json(dict(url=STUDIO_URL+"/#hybrid="+token))
            if self.path=="/api/projects":
                return self.json(STORE.create(multi_film=payload.get('multi_film') is True,canvas_model=payload.get('canvas_model') is True))
            if self.path=="/api/update":
                # 具体三维编辑必须携带来源画布；其余模块保留原有兼容保存入口。
                action=payload["action"];cid=payload.get("canvas_id") or (payload.get("payload",{}).get("canvas_id") if action=="apply_spatial_intent" else None)
                if action in ("prepare_translation","edit_translation","generate_assembly","assembly_relation","assembly_landing","apply_spatial_intent") and not cid:raise RevisionConflict('This editor has no canvas binding. Reload Translate before saving.')
                return self.json(STORE.update(payload["project_id"],payload["revision"],action,payload.get("payload",{}),canvas_id=cid))
            return self.json({"error":"Unknown action"},404)
        except RuntimeError as error:
            return self.json({"error":"SAM inference failed: "+str(error)},503)
        except PermissionError as error:
            # 记录具体失败接口和路径，权限错误不再只能靠浏览器概括提示排查。
            self.log_error("%s permission failure: %s",self.path,error)
            return self.json({"error":str(error)},403)
        except RevisionConflict as error:
            return self.json({"error":str(error)},409)
        except (ValueError,KeyError,TypeError,FileNotFoundError) as error:
            return self.json({"error":str(error)},400)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port",type=int,default=CONFIG.get("hybrid",{}).get("port",8890))
    args=parser.parse_args()
    # 启动失败时明确提示权限问题，不更改目录权限或修订文件。
    verify_workflow_access(STORE.root,EXTRACTION.root)
    server=ThreadingHTTPServer(("127.0.0.1",args.port),Handler)
    print(f"Fragments of Cinema Hybrid Workflow: http://127.0.0.1:{args.port}/",flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
