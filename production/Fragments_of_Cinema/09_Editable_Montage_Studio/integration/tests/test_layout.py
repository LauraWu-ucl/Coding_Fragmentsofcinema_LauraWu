"""检查项目限定布局、样例隔离、概念语义与连接保留。"""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import bridge

class LayoutTests(unittest.TestCase):
    def setUp(self):
        self.document=bridge.import_selection({"selected_record_ids":list(bridge.DATA.records)[:3]})
        self.ids=[f["fragment_id"] for f in self.document["fragments"]]
        self.document["connections"]=[dict(id="authored-edge",**{"from":self.ids[0],"to":self.ids[1]},
                                           kind="threshold",origin="authored",enabled=True,attributes={})]

    def arrange(self,**changes):
        payload=dict(project=self.document,fragment_ids=self.ids,count=3,query="openness",rule="openness",seed=42)
        payload.update(changes)
        return bridge.arrange_project(payload)

    def test_archive_layout_preserves_sources_edges_and_title(self):
        result=self.arrange()
        self.assertEqual(result["title"],self.document["title"])
        self.assertEqual(result["connections"],self.document["connections"])
        self.assertEqual([f["fragment_id"] for f in result["fragments"]],self.ids)
        self.assertEqual(result["generation"]["layout_run"]["concept_effect"],"Study note only")
        for before,after in zip(self.document["fragments"],result["fragments"]):
            self.assertEqual(before["source_derived"],after["source_derived"])
            self.assertEqual(before["assets"],after["assets"])
            self.assertNotIn("clip_score",after["arrangement"])

    def test_subset_layout_keeps_other_elements(self):
        result=self.arrange(fragment_ids=self.ids[:2],count=1)
        self.assertEqual(len(result["fragments"]),3)
        self.assertEqual(result["fragments"][1:],self.document["fragments"][1:])
        self.assertEqual(result["generation"]["layout_run"]["eligible_count"],2)
        self.assertEqual(result["generation"]["layout_run"]["arranged_count"],1)

    def test_unrelated_samples_and_invalid_counts_rejected(self):
        with self.assertRaises(ValueError):
            self.arrange(fragment_ids=[bridge.legacy.CATALOG[0]["fragment_id"]],count=1)
        with self.assertRaises(ValueError):
            self.arrange(count=4)
        self.document["fragments"][0]["deleted"]=True
        with self.assertRaises(ValueError):
            self.arrange()

    def test_rules_repeat_and_concept_does_not_move_archive(self):
        one=self.arrange(rule="isolation")
        again=self.arrange(rule="isolation",query="a different note")
        self.assertEqual([f["position"] for f in one["fragments"]],[f["position"] for f in again["fragments"]])
        fragmented=self.arrange(rule="fragmentation")
        self.assertNotEqual([f["rotation"] for f in one["fragments"]],[f["rotation"] for f in fragmented["fragments"]])

    def test_sample_clip_ranks_only_active_project_pool(self):
        project=bridge.legacy.generate(count=3)
        ids=[f["fragment_id"] for f in project["fragments"]]
        result=bridge.arrange_project(dict(project=project,fragment_ids=ids[:2],count=1,
                                          query="isolation",rule="tension",seed=42))
        self.assertEqual(result["generation"]["layout_run"]["concept_effect"],"CLIP ranking")
        self.assertTrue(set(result["generation"]["layout_run"]["arranged_fragment_ids"]).issubset(ids[:2]))
        self.assertEqual([f["fragment_id"] for f in result["fragments"]],ids)

if __name__=="__main__":
    unittest.main()
