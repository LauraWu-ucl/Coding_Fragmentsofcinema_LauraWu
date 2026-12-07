"""复用原编辑器 HTTP 服务，在独立端口增加档案导入与掩膜挂接。"""
import argparse
import importlib.util
import json
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
import bridge

ROOT=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("reference_studio_server",bridge.STUDIO/"server.py")
reference=importlib.util.module_from_spec(spec)
spec.loader.exec_module(reference)
reference.validate=bridge.validate

class Handler(reference.Handler):
    def do_GET(self):
        path=urlparse(self.path).path
        # 固定样式入口保持原接口与素材白名单不变。
        if path=="/cinematic-minimal.css":
            return self.send_bytes((bridge.PROJECT/"01_Project_Code/ui/cinematic-minimal.css").read_bytes(),"text/css")
        with bridge.LOCK:
            if path in ["/","/index.html","/studio.js","/studio.css","/model.js","/project-library.js","/spatial-plan.html"]:
                filename="index.html" if path=="/" else path.lstrip("/")
                mime={".html":"text/html; charset=utf-8",".js":"text/javascript; charset=utf-8",".css":"text/css; charset=utf-8"}[Path(filename).suffix]
                return self.send_bytes((ROOT/"static"/filename).read_bytes(),mime)
            if path.startswith("/api/pixel/"):
                _,_,_,fid,block=path.split("/")
                revision=parse_qs(urlparse(self.path).query).get("v",[None])[0]
                if fid in bridge.VARIANTS:
                    node=bridge.VARIANTS[fid].get(revision)
                    if node is None:
                        return self.send_json({"error":"Unknown mask revision"},400)
                    bridge.legacy.BY_ID[fid]=node
                try:
                    return self.send_bytes(bridge.legacy.pixel_asset(fid,int(block)),"image/png")
                except (ValueError,KeyError) as error:
                    return self.send_json({"error":str(error)},400)
            if path in bridge.PATHS:
                file=bridge.PATHS[path]
                if not file.is_file():
                    return self.send_json({"error":"Local image or mask unavailable"},404)
                return self.send_bytes(file.read_bytes(),"image/png" if file.suffix==".png" else "image/jpeg")
            return super().do_GET()

    def do_POST(self):
        # 仅代理固定本机服务；能力令牌绑定项目，浏览器无跨域写权限。
        if self.path=="/api/hybrid/session":
            if self.headers.get('Host') not in ('127.0.0.1:'+str(self.server.server_port),'localhost:'+str(self.server.server_port)):
                return self.send_json({'error':'Local host required'},403)
            if self.headers.get("Origin") not in (None,"http://"+self.headers.get("Host","")):
                return self.send_json({"error":"Cross-origin request rejected"},403)
            try:
                size=int(self.headers.get("Content-Length","0"))
                if not 0<size<=32*1024*1024:
                    raise ValueError("Invalid request size")
                payload=json.loads(self.rfile.read(size))
                if not isinstance(payload,dict):
                    raise ValueError("Expected a JSON object")
                request= Request("http://127.0.0.1:8890/api/studio/session",data=json.dumps(payload).encode(),headers={"Content-Type":"application/json"})
                with urlopen(request,timeout=60) as response:
                    return self.send_bytes(response.read(),status=response.status)
            except HTTPError as error:
                return self.send_bytes(error.read(),status=error.code)
            except URLError:
                return self.send_json({"error":"Hybrid Workflow is unavailable. Draft retained; start port 8890 or export JSON."},503)
            except (ValueError,TypeError) as error:
                return self.send_json({"error":str(error)},400)
        if self.path not in ["/api/import/selection","/api/attach-mask","/api/arrange-project","/api/project-fragments"]:
            with bridge.LOCK:
                return super().do_POST()
        if self.headers.get("Origin") not in (None,"http://"+self.headers.get("Host","")):
            return self.send_json({"error":"Cross-origin request rejected"},403)
        try:
            size=int(self.headers.get("Content-Length","0"))
            if not 0<size<=32*1024*1024:
                raise ValueError("Invalid request size")
            payload=json.loads(self.rfile.read(size))
            with bridge.LOCK:
                if self.path=="/api/project-fragments":
                    # 已确认片段从主项目读取，保持稳定 ID 和原始 PNG 引用。
                    result=bridge.project_fragments(payload["project_id"],payload.get("include_fullframes") is True,payload.get("confirmed_fragments"))
                elif self.path=="/api/import/selection":
                    result=bridge.import_selection(payload)
                elif self.path=="/api/arrange-project":
                    result=bridge.arrange_project(payload)
                else:
                    result=bridge.attach_mask(payload)
            return self.send_json(result)
        except (ValueError,KeyError,TypeError,StopIteration,FileNotFoundError) as error:
            return self.send_json({"error":str(error)},400)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port",type=int,default=7883)
    args=parser.parse_args()
    server=ThreadingHTTPServer(("127.0.0.1",args.port),Handler)
    print(f"Integrated Montage Studio: http://127.0.0.1:{args.port}/",flush=True)
    server.serve_forever()
