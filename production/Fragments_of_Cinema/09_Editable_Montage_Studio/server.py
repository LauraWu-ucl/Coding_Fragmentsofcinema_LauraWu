"""仅监听本机的独立原型服务，默认使用 7882 端口。"""
import argparse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import urlparse

from engine import ROOT, CATALOG, generate, pixel_asset, render_png, validate


class Handler(SimpleHTTPRequestHandler):
    def send_bytes(self, content, mime='application/json', status=200):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(content)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cache-Control', 'no-cache')
        self.end_headers()
        self.wfile.write(content)

    def send_json(self, data, status=200):
        self.send_bytes(json.dumps(data, ensure_ascii=False).encode(), status=status)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == '/api/catalog':
            self.send_json(CATALOG)
        elif path == '/api/health':
            self.send_json({'status': 'ok', 'prototype': 'editable-montage-studio', 'fixtures': len(CATALOG)})
        elif path.startswith('/api/pixel/'):
            try:
                _, _, _, fid, block = path.split('/')
                self.send_bytes(pixel_asset(fid, int(block)), 'image/png')
            except (ValueError, KeyError):
                self.send_json({'error': 'Unknown pixel asset.'}, 400)
        else:
            # 静态资源白名单阻止浏览运行脚本、模型缓存和其他项目目录。
            allowed = {f['assets'][role]['url'] for f in CATALOG for role in ('source', 'mask', 'cutout')}
            static = {'/': 'index.html', '/index.html': 'index.html', '/studio.css': 'studio.css', '/studio.js': 'studio.js', '/model.js': 'model.js'}
            if path in static:
                target = ROOT / 'static' / static[path]
            elif path in allowed:
                target = ROOT / path.lstrip('/')
            else:
                self.send_json({'error': 'Not found.'}, 404)
                return
            mime = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.png': 'image/png', '.jpg': 'image/jpeg'}[target.suffix]
            self.send_bytes(target.read_bytes(), mime)

    def do_POST(self):
        # 不允许跨站请求使用本机导出或推理接口。
        if self.headers.get('Origin') not in (None, f'http://{self.headers.get("Host")}'):
            self.send_json({'error': 'Cross-origin requests are not allowed.'}, 403)
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 32 * 1024 * 1024:
                raise ValueError('Request must be between 1 byte and 32 MB.')
            data = json.loads(self.rfile.read(length))
            if self.path == '/api/generate':
                self.send_json(generate(**data))
            elif self.path == '/api/validate':
                self.send_json(validate(data))
            elif self.path == '/api/export/png':
                self.send_bytes(render_png(data), 'image/png')
            else:
                self.send_json({'error': 'Not found.'}, 404)
        except (ValueError, KeyError, TypeError, OverflowError) as error:
            self.send_json({'error': str(error)}, 400)
        except Exception:
            # 保留客户端当前状态，并在控制台记录异常以便排查。
            import traceback
            traceback.print_exc()
            self.send_json({'error': 'Local operation failed. See the server log.'}, 500)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Independent cinematic montage studio')
    parser.add_argument('--port', type=int, default=7882)
    args = parser.parse_args()
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    print(f'Editable Montage Studio: http://127.0.0.1:{args.port}/', flush=True)
    server.serve_forever()
