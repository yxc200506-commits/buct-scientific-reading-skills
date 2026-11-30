import importlib.util
import pathlib
import unittest

MODULE_PATH = pathlib.Path(__file__).parents[1] / "scripts" / "check_anchors.py"
SPEC = importlib.util.spec_from_file_location("check_anchors", MODULE_PATH)
checker = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(checker)


class AnchorChecks(unittest.TestCase):
    def segment(self, target, pairs=None):
        return {
            "segment_id": "p1.s1",
            "source_lang": "en",
            "source": "Arm A measured 5 mm, whereas arm B measured 8 mm [2].",
            "target": target,
            "pairs": pairs or [
                {"source_anchor": "Arm A", "target_anchor": "A 组"},
                {"source_anchor": "arm B", "target_anchor": "B 组"},
            ],
        }

    def test_valid_anchored_translation(self):
        self.assertEqual([], checker.check_segment(self.segment("A 组测得 5 mm，而 B 组测得 8 mm [2]。")))

    def test_detects_swap_despite_equal_global_inventory(self):
        kinds = {x["kind"] for x in checker.check_segment(self.segment("A 组测得 8 mm，而 B 组测得 5 mm [2]。"))}
        self.assertIn("anchored_assignment", kinds)
        self.assertNotIn("quantity_inventory", kinds)

    def test_negation_and_reference(self):
        seg = {"segment_id": "p2.s1", "source_lang": "en", "source": "It did not change (Eq. 3).", "target": "它发生变化。", "pairs": []}
        kinds = {x["kind"] for x in checker.check_segment(seg)}
        self.assertEqual({"negation_presence", "protected_reference"}, kinds)

    def test_ambiguous_anchor_is_reported_not_guessed(self):
        seg = self.segment("A 组测得 5 mm，而 B 组测得 8 mm [2]。", [{"source_anchor": "Arm", "target_anchor": "组"}])
        self.assertIn("ambiguous_anchor", {x["kind"] for x in checker.check_segment(seg)})

    def test_documented_limitation_synonymic_hedge_can_warn(self):
        seg = {"segment_id": "p3.s1", "source_lang": "en", "source": "This may improve stability.", "target": "这有望提高稳定性。", "pairs": []}
        self.assertIn("hedge_presence", {x["kind"] for x in checker.check_segment(seg)})

    def test_percent_comparator_and_placeholder_are_protected(self):
        seg = {"segment_id": "p4.s1", "source_lang": "en", "source": "Yield was >5% <EQ_1>.", "target": "产率为 <5%。", "pairs": []}
        kinds = {x["kind"] for x in checker.check_segment(seg)}
        self.assertIn("quantity_inventory", kinds)
        self.assertIn("protected_placeholder", kinds)


if __name__ == "__main__":
    unittest.main()
