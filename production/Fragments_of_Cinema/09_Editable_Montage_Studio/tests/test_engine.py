"""验证未来世界布局契约、真实掩膜和导出的完整性。"""
import base64
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import CATALOG, ROOT, asset_path, generate, pixelate_color, render_png, validate


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.doc = generate()

    def test_real_clip_generation_is_deterministic_and_has_no_implicit_edges(self):
        self.assertEqual(self.doc, generate())
        self.assertEqual(len(self.doc['fragments']), 5)
        self.assertEqual(self.doc['connections'], [])
        self.assertIn('CLIP', self.doc['generation']['model'])
        for concept in ('isolation', 'openness', 'tension', 'fragmentation'):
            self.assertIs(validate(generate(concept, 17, 7, concept))['fragments'][0]['deleted'], False)

    def test_seed_changes_arrangement_but_preserves_fragment_ids(self):
        other = generate(seed=9)
        self.assertEqual([f['fragment_id'] for f in self.doc['fragments']], [f['fragment_id'] for f in other['fragments']])
        self.assertNotEqual(self.doc['fragments'][0]['position'], other['fragments'][0]['position'])

    def test_all_fixture_pixels_keep_exact_source_alpha_in_pixel_mode(self):
        from PIL import Image, ImageChops
        for fixture in CATALOG:
            image = Image.open(asset_path(fixture['assets']['cutout'])).convert('RGBA')
            self.assertEqual(image.getchannel('A').getextrema(), (0, 255))
            for block in (4, 8, 12, 16, 24, 32):
                changed = pixelate_color(image, block)
                self.assertIsNone(ImageChops.difference(image.getchannel('A'), changed.getchannel('A')).getbbox())
                self.assertNotEqual(image.tobytes(), changed.tobytes())

    def test_edit_save_reload_keeps_authored_and_derived_data(self):
        f = self.doc['fragments'][0]
        provenance = deepcopy(f['source_derived'])
        f['position'] = {'x': 723.5, 'y': 618}
        f['rotation'] = 37
        f['scale'] = {'x': 1.3, 'y': 2.1}
        f['authored']['attributes'] = {'future_world': {'walkable': True, 'height_m': 3.2}}
        f['deleted'] = True
        a, b = self.doc['fragments'][:2]
        self.doc['connections'] = [{'id': 'test-edge', 'from': a['fragment_id'], 'to': b['fragment_id'], 'kind': 'threshold', 'origin': 'authored', 'enabled': True, 'attributes': {'width_m': 1.5}}]
        restored = validate(json.loads(json.dumps(self.doc)))
        self.assertEqual(restored, self.doc)
        self.assertEqual(restored['fragments'][0]['source_derived'], provenance)

    def test_portable_bundle_includes_all_deleted_assets_and_detects_tampering(self):
        self.doc['fragments'][0]['deleted'] = True
        self.doc['asset_bundle'] = {}
        for f in self.doc['fragments']:
            self.doc['asset_bundle'][f['fragment_id']] = {role: 'data:image/' + ('jpeg' if role == 'source' else 'png') + ';base64,' + base64.b64encode(asset_path(f['assets'][role]).read_bytes()).decode() for role in ('source', 'mask', 'cutout')}
        self.assertEqual(validate(self.doc), self.doc)
        fid = self.doc['fragments'][0]['fragment_id']
        self.doc['asset_bundle'][fid]['mask'] = 'data:image/png;base64,YWJj'
        with self.assertRaisesRegex(ValueError, 'hash'):
            validate(self.doc)

    def test_provenance_and_mask_references_are_immutable(self):
        for field in ('source_scene_id', 'source_derived', 'assets', 'base_size', 'architectural_category'):
            changed = deepcopy(self.doc)
            changed['fragments'][0][field] = 'tampered'
            with self.assertRaisesRegex(ValueError, 'Immutable'):
                validate(changed)

    def test_bad_transforms_layers_and_dangling_edges_are_rejected(self):
        incomplete = deepcopy(self.doc)
        del incomplete['generation']
        with self.assertRaisesRegex(ValueError, 'Missing'):
            validate(incomplete)
        with self.assertRaisesRegex(ValueError, 'unique verified'):
            generate(selected_ids=[CATALOG[0]['fragment_id']] * 2)
        for value in (float('nan'), float('inf'), True, -100):
            changed = deepcopy(self.doc)
            changed['fragments'][0]['scale']['x'] = value
            with self.assertRaises(ValueError):
                validate(changed)
        changed = deepcopy(self.doc)
        changed['fragments'][0]['layer_order'] = changed['fragments'][1]['layer_order']
        with self.assertRaises(ValueError):
            validate(changed)
        changed = deepcopy(self.doc)
        changed['connections'] = [{'id': 'broken', 'from': 'unknown', 'to': changed['fragments'][0]['fragment_id'], 'kind': 'passage', 'origin': 'authored', 'enabled': True}]
        with self.assertRaises(ValueError):
            validate(changed)

    def test_png_transparency_metadata_and_mode_alpha_match(self):
        from PIL import Image, ImageChops
        self.doc['canvas']['transparent'] = True
        self.doc['fragments'][0]['rotation'] = 36
        original = Image.open(BytesIO(render_png(self.doc)))
        self.assertEqual(original.size, (2400, 1440))
        self.assertEqual(original.getpixel((0, 0))[3], 0)
        embedded = json.loads(original.info['FragmentsOfCinema'])
        self.assertEqual(embedded['fragments'], self.doc['fragments'])
        self.doc['render']['mode'] = 'pixel'
        pixel = Image.open(BytesIO(render_png(self.doc)))
        self.assertIsNone(ImageChops.difference(original.getchannel('A'), pixel.getchannel('A')).getbbox())
        self.assertNotEqual(original.tobytes(), pixel.tobytes())

    def test_deleted_fragment_not_rendered_and_can_be_restored(self):
        self.doc['canvas']['transparent'] = True
        first = render_png(self.doc)
        for f in self.doc['fragments']:
            f['deleted'] = True
        from PIL import Image
        self.assertIsNone(Image.open(BytesIO(render_png(self.doc))).getbbox())
        for f in self.doc['fragments']:
            f['deleted'] = False
        self.assertEqual(first, render_png(self.doc))


if __name__ == '__main__':
    unittest.main()
