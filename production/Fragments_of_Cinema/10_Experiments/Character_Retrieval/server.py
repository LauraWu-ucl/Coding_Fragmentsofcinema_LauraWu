"""仅监听本机 8900 的角色检索预览，不连接生产项目存储。"""
import argparse
import json
import re
import secrets
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from retrieval import DATA, ROOT, MODEL, retrieve, requests
import voxel
import encounter

# 只读复用既有 Three.js 文件，不复制或改写批准的基准。
PROJECT = ROOT.parents[1]
VENDOR = __import__('pathlib').Path(json.loads((PROJECT / 'project_config.json').read_text())['prototypes']['single_world']) / 'dist/vendor'

JOBS = {}
TOKEN = secrets.token_urlsafe(24)
LOCK = threading.Lock()


def save_result(result):
    # 原子保存独立研究记录与人工选择，不触碰项目、蒙太奇和 SAM 资产。
    folder = DATA / 'results'; folder.mkdir(parents=True, exist_ok=True)
    path = folder / (result['request_id'] + '.json')
    temp = path.with_suffix('.tmp'); temp.write_text(json.dumps(result, ensure_ascii=False, indent=2)); temp.replace(path)


def load_result(request_id):
    if not re.fullmatch(r'[0-9a-f]{32}', request_id):
        raise ValueError('Invalid request ID')
    path = DATA / 'results' / (request_id + '.json')
    if not path.is_file():
        raise ValueError('Research record not found')
    return json.loads(path.read_text())


def run_job(job_id, film, character):
    def progress(message):
        JOBS[job_id].update(message=message)
    try:
        result = retrieve(film, character, job_id, progress)
        save_result(result)
        JOBS[job_id].update(status='complete', message='Ready for review', result=result)
    except Exception as e:
        JOBS[job_id].update(status='error', message=str(e))


class Handler(BaseHTTPRequestHandler):
    def json(self, body, status=200):
        b = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status); self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store'); self.send_header('Content-Length', str(len(b)))
        self.send_header('X-Content-Type-Options', 'nosniff'); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        path = urlparse(self.path).path
        try:
            if path == '/api/config':
                return self.json({'token': TOKEN, 'model': MODEL})
            if path == '/api/library':
                return self.json(encounter.library())
            if path.startswith('/api/encounter/'):
                return self.json(encounter.read(path.split('/')[-1]))
            if path == '/api/history':
                records = []
                for p in sorted((DATA / 'results').glob('*.json'), key=lambda x: x.stat().st_mtime, reverse=True)[:20]:
                    r = json.loads(p.read_text()); records.append({k: r[k] for k in ('request_id', 'submitted', 'created_at', 'selected_image_id')})
                return self.json(records)
            if path.startswith('/api/job/'):
                key = path.split('/')[-1]
                if key not in JOBS:
                    return self.json({'error': 'Job unavailable after restart. Open its saved research record if complete.'}, 404)
                return self.json(JOBS[key])
            if path.startswith('/api/result/'):
                return self.json(load_result(path.split('/')[-1]))
            if path.startswith('/api/character-mask/'):
                # 恢复真实已保存推理记录；刷新不必重新运行 SAM，也不伪造候选。
                return self.json(voxel.SAM.load_run(path.split('/')[-1]))
            if path.startswith('/api/character/'):
                cid = path.split('/')[-1]
                if not re.fullmatch(r'[a-f0-9]{24}', cid):
                    raise ValueError('Invalid character identity')
                latest = DATA / 'characters' / cid / 'latest.json'
                return self.json(json.loads(latest.read_text()) if latest.exists() else None)
            if path.startswith('/snapshot-assets/'):
                digest=path.split('/')[-1]
                if not re.fullmatch(r'[a-f0-9]{64}',digest):raise ValueError('Invalid snapshot asset')
                file=DATA/'space_snapshots/media'/digest;content=file.with_name(digest+'.mime').read_text()
            elif path.startswith('/engine/') or path.startswith('/shared/') or path == '/reference-world/world.mjs':
                # 白名单只读复用批准的渲染和运动模块，不启动其他原型服务。
                shared=PROJECT/'01_Project_Code/hybrid_shell/static'
                routes={'/engine/shared-scene.mjs':shared/'world/shared-scene.mjs','/engine/controller.mjs':PROJECT/'10_Experiments/Cinematic_Interior/controller.mjs',
                    **{'/shared/'+n:shared/'translate'/n for n in ['geometry.mjs','navigation.mjs','semantic.mjs']},
                    '/shared/chair-benchmark.mjs':PROJECT/'10_Experiments/Semantic_Voxel_Chair/chair.mjs','/reference-world/world.mjs':VENDOR.parent/'world.mjs'}
                if path not in routes:raise ValueError('Unknown engine resource')
                file,content=routes[path],'text/javascript; charset=utf-8'
            elif path.startswith('/character-assets/'):
                relative = path[len('/character-assets/'):]
                valid = re.fullmatch(r'(sam/[a-f0-9]{64}/[0-9]+-(mask|cutout)\.png|references/[a-f0-9]{64}/reference\.png|characters/[a-f0-9]{24}/[a-f0-9]{24}/geometry\.json)', relative)
                if not valid:
                    raise ValueError('Invalid character asset path')
                file, content = DATA / relative, 'application/json' if relative.endswith('.json') else 'image/png'
            elif path in ('/vendor/three.module.js', '/vendor/three.core.min.js'):
                file, content = VENDOR / path.split('/')[-1], 'text/javascript; charset=utf-8'
            elif path.startswith('/thumbnails/'):
                if not re.fullmatch(r'/thumbnails/[0-9a-f]{64}\.jpg', path):
                    raise ValueError('Invalid thumbnail')
                file, content = DATA / path.lstrip('/'), 'image/jpeg'
            else:
                routes = {'/': ('index.html', 'text/html; charset=utf-8'), '/app.js': ('app.js', 'text/javascript; charset=utf-8'), '/character.js': ('character.js', 'text/javascript; charset=utf-8'), '/style.css': ('style.css', 'text/css; charset=utf-8'),'/library.js':('library.js','text/javascript; charset=utf-8'),'/encounter':('encounter.html','text/html; charset=utf-8'),'/encounter.js':('encounter.js','text/javascript; charset=utf-8'),'/encounter.css':('encounter.css','text/css; charset=utf-8')}
                if path not in routes:
                    return self.json({'error': 'Not found'}, 404)
                name, content = routes[path]; file = ROOT / 'static' / name
            b = file.read_bytes()
            self.send_response(200); self.send_header('Content-Type', content); self.send_header('Content-Length', str(len(b)))
            self.send_header('X-Content-Type-Options', 'nosniff'); self.send_header('Cache-Control', 'no-cache'); self.end_headers(); self.wfile.write(b)
        except (ValueError, FileNotFoundError) as e:
            self.json({'error': str(e)}, 400)

    def do_POST(self):
        try:
            # 会话令牌与同源检查限制本机写操作；不提供任意文件或 URL 代理。
            origin = self.headers.get('Origin')
            if origin and origin not in {f'http://127.0.0.1:{self.server.server_port}', f'http://localhost:{self.server.server_port}'}:
                return self.json({'error': 'Origin rejected'}, 403)
            if self.headers.get('X-Session-Token') != TOKEN:
                return self.json({'error': 'Refresh to obtain the local session token'}, 403)
            size = int(self.headers.get('Content-Length', 0))
            if not 0 < size <= 8192:
                raise ValueError('Invalid request size')
            body = json.loads(self.rfile.read(size))
            if self.path == '/api/invite':
                return self.json(encounter.invite(body))
            if self.path.startswith('/api/encounter/'):
                parts=self.path.split('/')
                if len(parts)!=5:raise ValueError('Unknown encounter action')
                if parts[4]=='place':return self.json(encounter.place(parts[3],body))
                if parts[4]=='chat':return self.json(encounter.chat(parts[3],body))
                raise ValueError('Unknown encounter action')
            if self.path in ('/api/segment', '/api/voxelise'):
                record = load_result(body.get('request_id', ''))
                if record.get('selected_image_id') != body.get('image_id'):
                    raise ValueError('Reference changed. Reload the selected reference before continuing.')
                if self.path == '/api/segment':
                    return self.json(voxel.segment(record, body))
                asset = voxel.build(record, body)
                with LOCK:
                    current = load_result(record['request_id'])
                    if current.get('selected_image_id') != asset['image_id']:
                        raise ValueError('Reference changed during generation. The prior asset remains intact; regenerate.')
                    voxel.persist_asset(asset)
                return self.json(asset)
            if self.path == '/api/retrieve':
                film, character = body.get('film_title', '').strip(), body.get('character_name', '').strip()
                if not film or not character or max(len(film), len(character)) > 140:
                    raise ValueError('Enter a film title and a character name, each within 140 characters.')
                with LOCK:
                    if any(j['status'] == 'running' for j in JOBS.values()):
                        return self.json({'error': 'A retrieval is running. Wait for it to finish.'}, 409)
                    key = uuid.uuid4().hex
                    JOBS[key] = {'status': 'running', 'message': 'Starting retrieval', 'submitted': {'film_title': film, 'character_name': character}}
                    threading.Thread(target=run_job, args=(key, film, character), daemon=True).start()
                return self.json({'request_id': key}, 202)
            if self.path == '/api/select':
                with LOCK:
                    r = load_result(body.get('request_id', ''))
                    image_id = body.get('image_id')
                    if image_id is not None and image_id not in {x['image_id'] for x in r['images']}:
                        raise ValueError('Image does not belong to this research record')
                    r['selected_image_id'] = image_id; save_result(r)
                    return self.json({'selected_image_id': image_id})
            return self.json({'error': 'Not found'}, 404)
        except (ValueError, TypeError, KeyError, FileNotFoundError) as e:
            self.json({'error': str(e)}, 400)
        except Exception as e:
            # 明确显示推理错误；不以假掩膜或默认角色悄悄替代。
            self.json({'error': 'Character processing failed: ' + str(e)}, 500)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--port', type=int, default=8900); args = parser.parse_args()
    DATA.mkdir(exist_ok=True)
    print(f'Character Retrieval: http://127.0.0.1:{args.port}/', flush=True)
    ThreadingHTTPServer(('127.0.0.1', args.port), Handler).serve_forever()
