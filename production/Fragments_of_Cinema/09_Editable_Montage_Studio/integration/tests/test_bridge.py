"""验证真实档案导入与编辑器之间的来源、掩膜、连接和历史兼容性。"""
from copy import deepcopy
from io import BytesIO
import base64
import json
from pathlib import Path
import sys
import tempfile
import unittest
from PIL import Image, ImageDraw

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import bridge

class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.ids=list(bridge.DATA.records)[:3]
        self.document=bridge.import_selection({"selected_record_ids":self.ids})

    def test_order_and_missing_masks(self):
        self.assertEqual([f["source_scene_id"] for f in self.document["fragments"]],self.ids)
        self.assertTrue(all(f["assets"]["mask"] is None for f in self.document["fragments"]))
        for f in self.document["fragments"]:
            self.assertEqual(f["source_derived"]["film_provenance"]["image_url"],bridge.DATA.records[f["source_scene_id"]]["image_url"])
            self.assertTrue(bridge.asset_path(f["assets"]["cutout"]).is_file())

    def test_four_hundred_sources(self):
        document=bridge.import_selection({"selected_record_ids":list(bridge.DATA.records)})
        self.assertEqual(len(document["fragments"]),400)

    def test_previous_projects_and_alpha(self):
        original=bridge.legacy.generate()
        bridge.validate(json.loads(json.dumps(original)))
        for f in original["fragments"]:
            with Image.open(bridge.asset_path(f["assets"]["cutout"])) as image:
                alpha=image.convert("RGBA").getchannel("A").tobytes()
                pixel=bridge.legacy.pixelate_color(image,32)
                self.assertEqual(alpha,pixel.getchannel("A").tobytes())

    def test_connections_roundtrip_and_png(self):
        doc=self.document
        a,b=doc["fragments"][:2]
        doc["connections"]=[{"id":"edge-1","from":a["fragment_id"],"to":b["fragment_id"],
                             "kind":"passage","origin":"authored","enabled":True,"attributes":{}}]
        doc["canvas"].update(width=640,height=400,transparent=True)
        loaded=bridge.validate(json.loads(json.dumps(doc)))
        self.assertEqual(loaded["connections"],doc["connections"])
        with Image.open(BytesIO(bridge.legacy.render_png(loaded))) as png:
            self.assertEqual(png.size,(640,400))
            self.assertEqual(json.loads(png.info["FragmentsOfCinema"])["connections"],doc["connections"])

    def test_mask_attachment_preserves_edits_and_revisions(self):
        document=deepcopy(self.document)
        fragment=document["fragments"][0]
        fragment["position"]={"x":420,"y":310}
        fragment["rotation"]=21
        fragment["scale"]={"x":.5,"y":.7}
        width,height=fragment["base_size"]
        mask=Image.new("L",(width,height))
        ImageDraw.Draw(mask).polygon([(width//4,0),(width,height//2),(width//3,height)],fill=255)
        stream=BytesIO();mask.save(stream,format="PNG")
        previous=bridge.MASK_ROOT
        try:
            with tempfile.TemporaryDirectory() as temporary:
                bridge.MASK_ROOT=Path(temporary)
                changed=bridge.attach_mask(dict(project=document,fragment_id=fragment["fragment_id"],
                                                mask="data:image/png;base64,"+base64.b64encode(stream.getvalue()).decode()))
                for key in ["position","rotation","scale","fragment_id","layer_order"]:
                    self.assertEqual(changed["fragments"][0][key],fragment[key])
                bridge.validate(document)
                bridge.validate(changed)
                piece=Image.open(bridge.asset_path(changed["fragments"][0]["assets"]["cutout"]))
                self.assertEqual(piece.getchannel("A").tobytes(),mask.tobytes())
        finally:
            bridge.MASK_ROOT=previous

    def test_missing_local_source_rejects_import(self):
        identity=self.ids[0]
        original=bridge.DATA.media[identity]["local_image_path"]
        try:
            bridge.DATA.media[identity]["local_image_path"]="images/nonexistent.jpg"
            with self.assertRaises(ValueError):
                bridge.import_selection({"selected_record_ids":[identity]})
        finally:
            bridge.DATA.media[identity]["local_image_path"]=original

    def test_invalid_ids_and_provenance(self):
        with self.assertRaises(ValueError):
            bridge.import_selection({"selected_record_ids":["missing"]})
        self.document["fragments"][0]["source_derived"]["film_provenance"]["film_title"]="fabricated"
        with self.assertRaises(ValueError):
            bridge.validate(self.document)

if __name__=="__main__":
    unittest.main()
