"""验证真实档案查询、复合筛选、分页、完整导出和独立媒体适配器。"""
import hashlib
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server import Archive, DEFAULT_INDEX, MediaAdapter, create_server


class ArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temporary.name)
        cls.media = MediaAdapter(cls.root / 'manifest.json', [cls.root])
        cls.archive = Archive(DEFAULT_INDEX, cls.media)
        cls.source_hash = hashlib.sha256(DEFAULT_INDEX.read_bytes()).hexdigest()

    @classmethod
    def tearDownClass(cls):
        assert hashlib.sha256(DEFAULT_INDEX.read_bytes()).hexdigest() == cls.source_hash
        cls.temporary.cleanup()

    def test_01_source_records(self):
        self.assertEqual(len(self.archive.records), 400)
        self.assertEqual(self.archive.summary()['films'], 291)
        self.assertEqual(self.archive.sha256, self.source_hash)

    def test_02_search_title_case_and_accents(self):
        result = self.archive.query({'q': ['sHiNiNg']})
        self.assertEqual(result['total'], 1)
        self.assertEqual(result['results'][0]['film_title'], 'THE SHINING')
        self.assertEqual(self.archive.query({'q': ['au revoir les enfants']})['total'], 4)

    def test_03_search_place_and_frame_id(self):
        self.assertEqual(self.archive.query({'q': ['train station platform']})['total'], 40)
        self.assertEqual(self.archive.query({'q': ['frame-227896.jpg']})['total'], 1)

    def test_04_combined_search_and_place(self):
        self.assertEqual(self.archive.query({'q': ['shining'], 'place': ['corridor']})['total'], 1)
        self.assertEqual(self.archive.query({'q': ['shining'], 'place': ['kitchen']})['total'], 0)

    def test_05_or_within_and_between(self):
        self.assertEqual(self.archive.query({'place': ['office', 'kitchen']})['total'], 80)
        self.assertEqual(self.archive.query({'place': ['office', 'kitchen'], 'film': ['win_win']})['total'], 3)
        self.assertEqual(self.archive.query({'place': ['office'], 'film': ['win_win'], 'keyword': ['office'], 'people': ['__unknown__'], 'face': ['__unknown__'], 'object': ['__unknown__']})['total'], 2)

    def test_06_unknown_is_not_absence(self):
        for category in ('object', 'people', 'face'):
            self.assertEqual(self.archive.query({category: ['__unknown__']})['total'], 400)
        for category, value in [('object', 'chair'), ('face', 'no_faces'), ('people', 'bill')]:
            self.assertEqual(self.archive.query({category: [value]})['total'], 0)

    def test_07_disjunctive_facet_counts(self):
        result = self.archive.query({'place': ['office'], 'film': ['win_win']})
        self.assertEqual(result['total'], 2)
        places = {f['value']: f['count'] for f in result['facets']['place']}
        self.assertEqual(places['office'], 2)
        self.assertEqual(places['kitchen'], 1)
        self.assertEqual(sum(places.values()), 5)
        unknown = next(f for f in result['facets']['object'] if f['value'] == '__unknown__')
        self.assertEqual(unknown['count'], 2)

    def test_08_pagination_complete_without_duplicates(self):
        ids = []
        for page in range(1, 18):
            result = self.archive.query({'page': [str(page)]})
            self.assertEqual(result['total'], 400)
            ids.extend(r['record_id'] for r in result['results'])
        self.assertEqual(len(ids), 400)
        self.assertEqual(len(set(ids)), 400)
        self.assertEqual(len(self.archive.query({'page': ['17']})['results']), 16)

    def test_09_page_clamping_and_validation(self):
        self.assertEqual(self.archive.query({'page': ['999']})['page'], 17)
        self.assertEqual(self.archive.query({'q': ['unfindableterm'], 'page': ['7']})['page'], 1)
        for params in ({'page': ['0']}, {'page_size': ['101']}, {'sort': ['invalid']}):
            with self.assertRaises(ValueError):
                self.archive.query(params)

    def test_10_stable_sort(self):
        for sort in ('title', 'place', 'source'):
            self.assertEqual(self.archive.query({'sort': [sort]}), self.archive.query({'sort': [sort]}))

    def test_11_selection_view_and_intersection(self):
        selected = self.archive.records[:2]
        params = {'selected_only': ['1'], 'id': [r['record_id'] for r in selected]}
        self.assertEqual(self.archive.query(params)['total'], 2)
        self.assertEqual(self.archive.query({'selected_only': ['1']})['total'], 0)
        self.assertEqual(self.archive.query({**params, 'place': ['corridor']})['total'], 0)

    def test_12_export_order_metadata_and_unknown_scene(self):
        ids = [self.archive.records[5]['record_id'], self.archive.records[0]['record_id']]
        result = self.archive.export({'record_ids': [*ids, ids[0]], 'filters': {'place': ['courtyard']}})
        self.assertEqual(result['selected_record_ids'], ids)
        self.assertEqual(result['selection_count'], 2)
        self.assertEqual(result['source_sha256'], self.source_hash)
        self.assertEqual(result['scenes'][0]['metadata'], self.archive.by_id[ids[0]])
        self.assertIsNone(result['scenes'][0]['scene_id'])
        self.assertEqual(result['selected_scene_ids'], [])
        self.assertEqual(result['scenes'][1]['selection_order'], 2)

    def test_13_export_invalid_ids(self):
        for value in ([], ['not-an-id'], [42], 'bad'):
            with self.assertRaises(ValueError):
                self.archive.export({'record_ids': value})

    def test_14_current_media_fallbacks(self):
        summary = self.archive.summary()
        self.assertEqual(summary['local_images'], 0)
        self.assertEqual(summary['playable_videos'], 0)
        recorded_video = next(r for r in self.archive.records if r.get('video_url'))
        self.assertEqual(self.media.resolve(recorded_video)['video_status'], 'permission_required')
        self.assertTrue(all(self.media.resolve(r)['image_reference'] for r in self.archive.records))


class MediaAndHTTPTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.manifest = self.root / 'manifest.json'
        self.record = json.loads(DEFAULT_INDEX.read_text().splitlines()[0])
        self.image = self.root / 'exact.png'
        # 仅用于适配器验证的独立测试文件，不会进入真实媒体映射或界面。
        self.image.write_bytes(bytes.fromhex('89504e470d0a1a0a') + b'test-fixture')
        self.video = self.root / 'permitted.mp4'
        self.video.write_bytes(b'fixture-video-bytes-for-range-test')
        self.index = self.root / 'index.jsonl'
        self.index.write_text(json.dumps(self.record) + '\n')
        self.adapter = MediaAdapter(self.manifest, [self.root])

    def tearDown(self):
        self.temporary.cleanup()

    def mapping(self, entry):
        self.manifest.write_text(json.dumps({'assets': {self.record['record_id']: entry}}))

    def test_15_exact_local_image_mapping(self):
        self.mapping({'image_path': 'exact.png', 'provenance': 'Test mapping only'})
        media = self.adapter.resolve(self.record)
        self.assertEqual(media['image_status'], 'local')
        self.assertTrue(media['image_src'].endswith('/image'))
        self.assertEqual(media['mapping_provenance'], 'Test mapping only')

    def test_16_missing_and_wrong_identity(self):
        self.mapping({'image_path': 'missing.png'})
        self.assertEqual(self.adapter.resolve(self.record)['image_status'], 'unavailable')
        self.manifest.write_text(json.dumps({'assets': {'other-id': {'image_path': 'exact.png'}}}))
        self.assertEqual(self.adapter.resolve(self.record)['image_status'], 'unavailable')

    def test_17_path_and_protocol_restrictions(self):
        self.mapping({'image_path': '/etc/hosts', 'video_url': 'javascript:alert(1)', 'playback_permitted': True, 'permission_evidence': 'test'})
        self.assertEqual(self.adapter.resolve(self.record)['image_status'], 'unavailable')
        self.assertIsNone(self.adapter.resolve(self.record)['video_src'])
        outside = self.root / 'outside-link.png'
        outside.symlink_to('/etc/hosts')
        self.mapping({'image_path': str(outside)})
        self.assertEqual(self.adapter.resolve(self.record)['image_status'], 'unavailable')

    def test_18_video_requires_permission_and_evidence(self):
        self.mapping({'video_path': 'permitted.mp4'})
        self.assertEqual(self.adapter.resolve(self.record)['video_status'], 'permission_required')
        self.mapping({'video_path': 'permitted.mp4', 'playback_permitted': True})
        self.assertIsNone(self.adapter.resolve(self.record)['video_src'])
        self.mapping({'video_path': 'permitted.mp4', 'playback_permitted': True, 'permission_evidence': 'Synthetic permission for test'})
        self.assertEqual(self.adapter.resolve(self.record)['video_status'], 'playable')

    def test_19_explicit_remote_video_adapter(self):
        self.mapping({'video_url': 'https://example.org/permitted.mp4', 'playback_permitted': True, 'permission_evidence': 'Test-only adapter input'})
        self.assertEqual(self.adapter.resolve(self.record)['video_src'], 'https://example.org/permitted.mp4')

    def test_21_metadata_relative_path(self):
        nested = self.root / 'sidecar'
        nested.mkdir()
        adapter = MediaAdapter(nested / 'manifest.json', [self.root])
        archive = Archive(self.index, adapter)
        record = {**self.record, 'local_image_path': 'exact.png'}
        self.assertEqual(archive.media.resolve(record)['local_image_path'], str(self.image.resolve()))

    def test_20_http_routes_export_media_and_range(self):
        self.mapping({'image_path': 'exact.png', 'video_path': 'permitted.mp4', 'playback_permitted': True, 'permission_evidence': 'Test fixture'})
        server = create_server(self.index, self.manifest, [self.root], port=0)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        base = f'http://127.0.0.1:{server.server_port}'
        try:
            with urlopen(base + '/') as response:
                self.assertEqual(response.status, 200)
                self.assertIn(b'Fragments of Cinema', response.read())
            with urlopen(base + '/api/scenes?' + urlencode({'q': '1900'})) as response:
                self.assertEqual(json.load(response)['total'], 1)
            source = self.adapter.resolve(self.record)['video_src']
            with urlopen(Request(base + source, headers={'Range': 'bytes=2-7'})) as response:
                self.assertEqual(response.status, 206)
                self.assertEqual(response.read(), self.video.read_bytes()[2:8])
            with self.assertRaises(HTTPError) as error:
                urlopen(Request(base + source, headers={'Range': 'bytes=999-1000'}))
            self.assertEqual(error.exception.code, 416)
            request = Request(base + '/api/export', data=json.dumps({'record_ids': [self.record['record_id']]}).encode(), headers={'Content-Type': 'application/json'})
            with urlopen(request) as response:
                self.assertIn('attachment', response.headers['Content-Disposition'])
                self.assertEqual(json.load(response)['selection_count'], 1)
            for path in ('/server.py', '/../server.py', '/api/scene/bad'):
                with self.assertRaises(HTTPError) as error:
                    urlopen(base + path)
                self.assertEqual(error.exception.code, 404)
            bad_export = Request(base + '/api/export', data=b'{"record_ids":["bad"]}', headers={'Content-Type': 'application/json'})
            with self.assertRaises(HTTPError) as error:
                urlopen(bad_export)
            self.assertEqual(error.exception.code, 400)
        finally:
            server.shutdown()
            server.server_close()
            worker.join()


if __name__ == '__main__':
    unittest.main(verbosity=2)
