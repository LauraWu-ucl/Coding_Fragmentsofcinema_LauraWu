"""独立电影档案服务：只读元数据，媒体映射与原档案分离，使用 Python 标准库。"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import mimetypes
import re
import unicodedata
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

ROOT = Path(__file__).resolve().parent
DEFAULT_INDEX = Path('/Users/wudi/Documents/Codex/2026-11-03/referenced-chatgpt-conversation-this-is-an/outputs/Panoramas_of_Cinema_Archive_Study/data/candidates.jsonl')
UNKNOWN = '__unknown__'
CATEGORIES = ('place', 'object', 'people', 'face', 'film', 'keyword')


def normalized(value):
    """统一重音、大小写和分隔符，使片名与标签查询更自然。"""
    value = unicodedata.normalize('NFKD', str(value)).casefold()
    return ''.join(c for c in value if not unicodedata.combining(c)).replace('_', ' ').replace('-', ' ')


def safe_url(value):
    """仅允许明确的网页链接，防止元数据被当成可执行链接。"""
    if isinstance(value, str) and urlparse(value).scheme in ('http', 'https') and urlparse(value).netloc:
        return value
    return None


def label_values(record, category):
    """空标签表示未知，不把查询条件或文件名推断成视觉事实。"""
    if category == 'film':
        return [record['film_id']]
    if category == 'keyword':
        values = list(record.get('keyword_labels') or [])
        for field in ('place', 'object', 'people', 'face'):
            values.extend(record.get(field + '_labels') or [])
        return list(dict.fromkeys(values)) or [UNKNOWN]
    return list(record.get(category + '_labels') or []) or [UNKNOWN]


class MediaAdapter:
    """只接受显式记录 ID 映射，不把同名文件或其他数据集图片冒充为本帧。"""
    def __init__(self, manifest, roots):
        self.manifest = Path(manifest)
        self.roots = [Path(p).resolve() for p in roots]
        self.metadata_root = self.manifest.parent

    def entries(self):
        # 媒体映射可单独更新；主元数据文件始终不被写入。
        if not self.manifest.exists():
            return {}
        data = json.loads(self.manifest.read_text(encoding='utf-8'))
        return data.get('assets', {})

    def local_file(self, value, kind, base=None):
        if not isinstance(value, str) or not value:
            return None
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = (base or self.manifest.parent) / path
        path = path.resolve()
        if not any(path.is_relative_to(root) for root in self.roots) or not path.is_file():
            return None
        mime = mimetypes.guess_type(str(path))[0] or ''
        return path if mime.startswith(kind + '/') else None

    def mapped_file(self, record, entry, kind):
        # 主索引中的相对路径以索引目录为基准，旁路映射以映射文件目录为基准。
        if entry.get(kind + '_path'):
            return self.local_file(entry[kind + '_path'], kind)
        return self.local_file(record.get('local_' + kind + '_path'), kind, self.metadata_root)

    def resolve(self, record):
        entry = self.entries().get(record['record_id'], {})
        image = self.mapped_file(record, entry, 'image')
        video = self.mapped_file(record, entry, 'video')
        # 远程或本地视频播放均须有明确许可和可追溯依据；观察到 URL 不等于获准播放。
        permitted = entry.get('playback_permitted') is True and bool(entry.get('permission_evidence'))
        remote = safe_url(entry.get('video_url'))
        playable = bool(permitted and (video or remote))
        prefix = '/api/media/' + quote(record['record_id'], safe='')
        return {
            'image_status': 'local' if image else 'unavailable',
            'image_src': prefix + '/image' if image else None,
            'image_reference': safe_url(record.get('image_url')),
            'local_image_path': str(image) if image else None,
            'video_status': 'playable' if playable else ('permission_required' if video or remote or record.get('video_url') else 'unavailable'),
            'video_src': (prefix + '/video' if video else remote) if playable else None,
            'video_reference': safe_url(record.get('video_url')),
            'local_video_path': str(video) if video else None,
            'source_url': safe_url(record.get('source_url')),
            'permission_evidence': entry.get('permission_evidence') if permitted else None,
            'mapping_provenance': entry.get('provenance'),
        }

    def file_for(self, record, kind):
        media = self.resolve(record)
        if kind == 'video' and media['video_status'] != 'playable':
            return None
        entry = self.entries().get(record['record_id'], {})
        return self.mapped_file(record, entry, kind)


class Archive:
    """从既有 JSONL 索引读取原始记录，搜索与分页均在独立内存索引中完成。"""
    def __init__(self, index, media):
        self.index = Path(index).resolve()
        raw = self.index.read_bytes()
        self.sha256 = hashlib.sha256(raw).hexdigest()
        self.records = [json.loads(line) for line in raw.decode('utf-8-sig').splitlines() if line.strip()]
        self.by_id = {r['record_id']: r for r in self.records}
        if len(self.by_id) != len(self.records):
            raise ValueError('Duplicate stable record IDs in source index')
        self.media = media
        self.media.metadata_root = self.index.parent
        self.values = {r['record_id']: {c: label_values(r, c) for c in CATEGORIES} for r in self.records}
        self.text = {r['record_id']: normalized(' '.join([r['film_title'], r['film_id'], r['record_id'], r.get('source_frame_id') or '', *[v for c in CATEGORIES if c != 'film' for v in self.values[r['record_id']][c] if v != UNKNOWN]])) for r in self.records}
        self.vocabulary = {c: {} for c in CATEGORIES}
        for r in self.records:
            for c in CATEGORIES:
                for value in self.values[r['record_id']][c]:
                    self.vocabulary[c][value] = r['film_title'] if c == 'film' else ('Unknown / unlabelled' if value == UNKNOWN else value.replace('_', ' ').capitalize())
        vocabulary_file = self.index.parent / 'filter_vocabulary.csv'
        if vocabulary_file.exists():
            # 只为已有词表提供零结果选项，不声称任何记录具有这些标签。
            mapping = {'objects_list': 'object', 'characters_list': 'people', 'faces_list': 'face'}
            with vocabulary_file.open(encoding='utf-8-sig') as handle:
                for row in csv.DictReader(handle):
                    category = mapping.get(row['category'])
                    if category and ',' not in row['value']:
                        self.vocabulary[category][row['value']] = row['value'].replace('_', ' ').capitalize()

    def matches(self, record, params, ignore=None):
        rid = record['record_id']
        terms = normalized(params.get('q', [''])[0]).split()
        if not all(term in self.text[rid] for term in terms):
            return False
        for category in CATEGORIES:
            selected = params.get(category, [])
            if selected and category != ignore and not set(selected).intersection(self.values[rid][category]):
                return False
        # 选中视图仍允许使用同一套组合筛选和分页。
        if params.get('selected_only') == ['1'] and rid not in params.get('id', []):
            return False
        return True

    def decorate(self, record):
        return {**record, 'media': self.media.resolve(record)}

    def query(self, params):
        page = int(params.get('page', ['1'])[0])
        size = int(params.get('page_size', ['24'])[0])
        if page < 1 or not 1 <= size <= 100:
            raise ValueError('page >= 1 and page_size between 1 and 100 required')
        rows = [r for r in self.records if self.matches(r, params)]
        order = params.get('sort', ['title'])[0]
        if order not in ('title', 'source', 'place'):
            raise ValueError('Unsupported sort order')
        rows.sort(key=lambda r: ((r.get('display_rank', 0) if order == 'source' else normalized(' '.join(r.get('place_labels') or [])) if order == 'place' else normalized(r['film_title'])), r['record_id']))
        pages = max(1, (len(rows) + size - 1) // size)
        page = min(page, pages)
        facets = {}
        for c in CATEGORIES:
            counts = dict.fromkeys(self.vocabulary[c], 0)
            for r in self.records:
                if self.matches(r, params, ignore=c):
                    for value in self.values[r['record_id']][c]:
                        counts[value] = counts.get(value, 0) + 1
            facets[c] = [{'value': v, 'label': label, 'count': counts[v]} for v, label in sorted(self.vocabulary[c].items(), key=lambda item: (item[0] != UNKNOWN, item[1].casefold()))]
        start = (page - 1) * size
        return {'total': len(rows), 'archive_total': len(self.records), 'page': page, 'page_size': size, 'pages': pages, 'start': start + 1 if rows else 0, 'end': min(start + size, len(rows)), 'results': [self.decorate(r) for r in rows[start:start + size]], 'facets': facets}

    def summary(self):
        media = [self.media.resolve(r) for r in self.records]
        return {'records': len(self.records), 'films': len({r['film_id'] for r in self.records}), 'local_images': sum(m['image_status'] == 'local' for m in media), 'playable_videos': sum(m['video_status'] == 'playable' for m in media), 'source_index': str(self.index), 'source_sha256': self.sha256, 'observed_on': sorted({r.get('observed_on', '') for r in self.records}), 'identity_note': 'Selections use stable record_id. Provider scene_id and timestamps remain null when unknown.'}

    def export(self, payload):
        ids = payload.get('record_ids')
        if not isinstance(ids, list) or not ids or len(ids) > len(self.records) or any(not isinstance(rid, str) for rid in ids):
            raise ValueError('Provide a non-empty record_ids list within archive size')
        ids = list(dict.fromkeys(ids))
        if any(rid not in self.by_id for rid in ids):
            raise ValueError('Unknown record ID')
        # 保留选择顺序、真实的空 scene_id、完整原始元数据与来源指纹。
        return {'schema': 'fragments-of-cinema.selection', 'schema_version': 1, 'exported_at': datetime.now(timezone.utc).isoformat(), 'source_index': str(self.index), 'source_sha256': self.sha256, 'selection_count': len(ids), 'selected_record_ids': ids, 'selected_scene_ids': [self.by_id[rid]['scene_id'] for rid in ids if self.by_id[rid].get('scene_id') is not None], 'identity_note': self.summary()['identity_note'], 'filter_snapshot': payload.get('filters', {}), 'scenes': [{'selection_order': n + 1, 'record_id': rid, 'scene_id': self.by_id[rid].get('scene_id'), 'metadata': self.by_id[rid], 'media_availability': self.media.resolve(self.by_id[rid])} for n, rid in enumerate(ids)]}


class Handler(BaseHTTPRequestHandler):
    """仅暴露静态文件与只读档案接口；导出在响应中生成，不修改服务器文件。"""
    def send_bytes(self, data, mime, status=200, headers=None):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; media-src 'self' https: http:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(data)

    def send_json(self, data, status=200, headers=None):
        self.send_bytes(json.dumps(data, ensure_ascii=False).encode(), 'application/json; charset=utf-8', status, headers)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        archive = self.server.archive
        try:
            # 仅暴露固定主题文件，不引入任意文件访问。
            if path == '/cinematic-minimal.css':
                return self.send_bytes((ROOT.parent/'ui/cinematic-minimal.css').read_bytes(),'text/css')
            if path == '/api/summary':
                return self.send_json(archive.summary())
            if path == '/api/scenes':
                return self.send_json(archive.query(parse_qs(parsed.query)))
            if path.startswith('/api/scene/'):
                record = archive.by_id.get(path[len('/api/scene/'):])
                return self.send_json(archive.decorate(record)) if record else self.send_json({'error': 'Record not found'}, 404)
            if path.startswith('/api/media/'):
                rid, kind = path[len('/api/media/'):].rsplit('/', 1)
                record = archive.by_id.get(rid)
                asset = archive.media.file_for(record, kind) if record and kind in ('image', 'video') else None
                if not asset:
                    return self.send_json({'error': 'Media unavailable'}, 404)
                return self.serve_media(asset)
            files = {'/': 'index.html', '/index.html': 'index.html', '/app.js': 'app.js', '/styles.css': 'styles.css', '/favicon.svg': 'favicon.svg'}
            if path in files:
                file = ROOT / 'static' / files[path]
                return self.send_bytes(file.read_bytes(), mimetypes.guess_type(file)[0] or 'application/octet-stream')
            return self.send_json({'error': 'Not found'}, 404)
        except (ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
            return self.send_json({'error': str(error)}, 400)

    def serve_media(self, path):
        # 实现字节范围，确保本地 HTML5 视频可以拖动进度并正确返回 206/416。
        size = path.stat().st_size
        start, end, status = 0, size - 1, 200
        headers = {'Accept-Ranges': 'bytes'}
        byte_range = self.headers.get('Range')
        if byte_range:
            match = re.fullmatch(r'bytes=(\d*)-(\d*)', byte_range)
            if not match or not any(match.groups()):
                return self.send_bytes(b'', 'application/octet-stream', 416, {'Content-Range': f'bytes */{size}'})
            left, right = match.groups()
            if left:
                start, end = int(left), min(int(right), size - 1) if right else size - 1
            else:
                start = max(0, size - int(right))
            if start >= size or end < start:
                return self.send_bytes(b'', 'application/octet-stream', 416, {'Content-Range': f'bytes */{size}'})
            status = 206
            headers['Content-Range'] = f'bytes {start}-{end}/{size}'
        with path.open('rb') as file:
            file.seek(start)
            data = file.read(end - start + 1)
        return self.send_bytes(data, mimetypes.guess_type(path)[0] or 'application/octet-stream', status, headers)

    def do_POST(self):
        if self.path != '/api/export':
            return self.send_json({'error': 'Not found'}, 404)
        # 只接受本机同源导出，限制请求大小，拒绝无效或未知的记录 ID。
        origin = self.headers.get('Origin')
        if origin and origin not in (f'http://127.0.0.1:{self.server.server_port}', f'http://localhost:{self.server.server_port}'):
            return self.send_json({'error': 'Cross-origin request rejected'}, 403)
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 262144:
                raise ValueError('Invalid request length')
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict):
                raise ValueError('JSON object required')
            result = self.server.archive.export(payload)
            return self.send_json(result, headers={'Content-Disposition': 'attachment; filename="fragments-selection.json"'})
        except (ValueError, TypeError, KeyError) as error:
            return self.send_json({'error': str(error)}, 400)


def create_server(index=DEFAULT_INDEX, manifest=ROOT / 'media_manifest.json', roots=None, port=8876):
    """独立启动，不导入 Gradio、不覆盖其他端口上的服务。"""
    media = MediaAdapter(manifest, roots or [ROOT / 'media', Path(index).parent])
    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    server.archive = Archive(index, media)
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', type=Path, default=DEFAULT_INDEX)
    parser.add_argument('--manifest', type=Path, default=ROOT / 'media_manifest.json')
    parser.add_argument('--media-root', type=Path, action='append', default=[])
    parser.add_argument('--port', type=int, default=8876)
    args = parser.parse_args()
    server = create_server(args.index, args.manifest, [ROOT / 'media', args.index.parent, *args.media_root], args.port)
    print(f'Fragments of Cinema: http://127.0.0.1:{server.server_port}', flush=True)
    print(f'Read-only index: {args.index}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
