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

    def test_case_sensitive_prefix_decimal_and_equivalent_bounds(self):
        seg = {
            "segment_id": "p1.s2", "source_lang": "en",
            "source": "Spectrometer A produced at least 1.25 mW, while B remained < 2.50 MW.",
            "target": "光谱仪 A 产生不少于 1.25 mW，而 B 保持低于 2.50 MW。",
            "pairs": [{"source_anchor": "Spectrometer A", "target_anchor": "光谱仪 A"},
                      {"source_anchor": "B", "target_anchor": "B"}],
        }
        self.assertEqual([], checker.check_segment(seg))
        bad = dict(seg, target="光谱仪 A 产生不少于 1.25 MW，而 B 保持低于 2.50 mW。")
        self.assertIn("quantity_inventory", {x["kind"] for x in checker.check_segment(bad)})

    def test_bound_no_more_than_is_not_factual_negation(self):
        seg = {"segment_id": "p1.s3", "source_lang": "en", "source": "Bias was no more than 3 mV.",
               "target": "偏压至多为 3 mV。", "pairs": []}
        self.assertEqual([], checker.check_segment(seg))

    def test_common_inclusive_bounds_are_equivalent_not_negation(self):
        equivalents = [
            ("Not less than 3.0 mV was observed.", "记录值不少于 3.0 mV。"),
            ("The bias was no less than 3.0 mV.", "偏压不低于 3.0 mV。"),
            ("The bias was not more than 3.0 mV.", "偏压不超过 3.0 mV。"),
            ("The bias was no greater than 3.0 mV.", "偏压至多为 3.0 mV。"),
            ("No fewer than 3.0 mV was required.", "所需值至少为 3.0 mV。"),
        ]
        for source, target in equivalents:
            with self.subTest(source=source):
                seg = {"segment_id": "bound", "source_lang": "en", "source": source,
                       "target": target, "pairs": []}
                self.assertEqual([], checker.check_segment(seg))

    def test_inclusive_and_strict_bounds_are_not_equivalent(self):
        seg = {"segment_id": "bound", "source_lang": "en",
               "source": "The bias was not less than 3.0 mV.",
               "target": "偏压高于 3.0 mV。", "pairs": []}
        self.assertEqual({"quantity_inventory"}, {x["kind"] for x in checker.check_segment(seg)})

    def test_bound_suppression_does_not_hide_free_text_negation(self):
        seg = {"segment_id": "neg", "source_lang": "en",
               "source": "The result was not less than remarkable at 3.0 mV.",
               "target": "结果在 3.0 mV 时十分显著。", "pairs": []}
        self.assertEqual({"negation_presence"}, {x["kind"] for x in checker.check_segment(seg)})

    def test_under_quantity_operating_noun_is_a_condition(self):
        examples = [
            ("Under 295 K illumination, arm D recovered.", "在 295 K 照明下，D 臂恢复。"),
            ("Under 0.80 V bias, the trace was stable.", "在 0.80 V 偏置下，曲线保持稳定。"),
            ("Under 2 V load, the panel flexed.", "在 2 V 载荷下，面板发生弯曲。"),
        ]
        for source, target in examples:
            with self.subTest(source=source):
                seg = {"segment_id": "condition", "source_lang": "en",
                       "source": source, "target": target, "pairs": []}
                self.assertEqual([], checker.check_segment(seg))

    def test_under_bare_quantity_and_partitive_remain_bounds(self):
        examples = [
            ("The supply remained under 5 V.", "电源保持低于 5 V。"),
            ("Under 1 mW of power, the device stopped.", "功率低于 1 mW 时，器件停止。"),
        ]
        for source, target in examples:
            with self.subTest(source=source):
                seg = {"segment_id": "bound", "source_lang": "en",
                       "source": source, "target": target, "pairs": []}
                self.assertEqual([], checker.check_segment(seg))

    def test_operating_condition_does_not_hide_reversal_or_negation(self):
        reversed_bound = {"segment_id": "direction", "source_lang": "en",
                          "source": "Under 0.80 V bias, the trace was stable.",
                          "target": "偏压高于 0.80 V 时，曲线保持稳定。", "pairs": []}
        self.assertIn("quantity_inventory",
                      {x["kind"] for x in checker.check_segment(reversed_bound)})
        missing_negation = {"segment_id": "neg", "source_lang": "en",
                            "source": "Under 5 V bias, the signal did not change.",
                            "target": "在 5 V 偏置下，信号发生变化。", "pairs": []}
        self.assertIn("negation_presence",
                      {x["kind"] for x in checker.check_segment(missing_negation)})

    def test_terminal_integer_and_decimal_periods_split_local_assignments(self):
        for first_value in ("3 mV", "3.0 mV"):
            with self.subTest(first_value=first_value):
                seg = {"segment_id": "sentences", "source_lang": "en",
                       "source": f"Arm A measured {first_value}. Arm B measured 8 mV.",
                       "target": f"A 组测得 {first_value}。B 组测得 8 mV。",
                       "pairs": [{"source_anchor": "Arm A", "target_anchor": "A 组"},
                                 {"source_anchor": "Arm B", "target_anchor": "B 组"}]}
                self.assertEqual([], checker.check_segment(seg))

    def test_inventory_catches_omission_duplicate_and_definition(self):
        inventory = [
            {"source_id": "p1", "source": "The panel remained stable."},
            {"source_id": "p2", "kind": "negative result", "source": "No gain was observed by the modulation layer (ML).",
             "locked_definition": {"source_expansion": "modulation layer", "source_acronym": "ML",
                                   "target_expansion": "调制层", "target_acronym": "ML"}},
            {"source_id": "cap1", "kind": "caption", "source": "Figure 1. Coated panel."},
        ]
        data = {"source_inventory": inventory, "segments": [
            {"segment_id": "s1", "source_id": "p1", "source_lang": "en", "source": inventory[0]["source"], "target": "该面板保持稳定。", "pairs": []},
            {"segment_id": "s2", "source_id": "p1", "source_lang": "en", "source": inventory[0]["source"], "target": "该面板保持稳定。", "pairs": []},
            {"segment_id": "s3", "source_id": "p2", "source_lang": "en", "source": inventory[1]["source"], "target": "未观察到 ML 的增益。", "pairs": []},
        ]}
        kinds = {x["kind"] for x in checker.check_coverage(data)}
        self.assertEqual({"duplicate_source_segment", "missing_locked_definition", "missing_source_segment"}, kinds)

    def test_repeated_inventory_id_warns_without_false_coverage_decision(self):
        data = {"source_inventory": [{"source_id": "p", "source": "First."}, {"source_id": "p", "source": "Second."}],
                "segments": [{"segment_id": "s", "source_id": "p", "source": "First.", "target": "第一。"}]}
        findings = checker.check_coverage(data)
        self.assertEqual(["ambiguous_source_id"], [x["kind"] for x in findings])

    def test_inventory_detects_reordering_and_untracked_extra_segment(self):
        inventory = [{"source_id": "a", "source": "First."},
                     {"source_id": "b", "source": "Second."}]
        reversed_data = {"source_inventory": inventory, "segments": [
            {"segment_id": "b", "source_id": "b", "source": "Second.", "target": "第二。"},
            {"segment_id": "a", "source_id": "a", "source": "First.", "target": "第一。"},
        ]}
        self.assertEqual({"source_order_mismatch"},
                         {x["kind"] for x in checker.check_coverage(reversed_data)})

        extra_data = {"source_inventory": inventory, "segments": [
            {"segment_id": "a", "source_id": "a", "source": "First.", "target": "第一。"},
            {"segment_id": "b", "source_id": "b", "source": "Second.", "target": "第二。"},
            {"segment_id": "x", "source": "Extra.", "target": "额外。"},
        ]}
        self.assertEqual({"untracked_source_segment"},
                         {x["kind"] for x in checker.check_coverage(extra_data)})

    def test_inventory_order_is_not_required_without_inventory(self):
        data = {"segments": [{"segment_id": "x", "source": "Extra.", "target": "额外。"}]}
        self.assertEqual([], checker.check_coverage(data))


if __name__ == "__main__":
    unittest.main()
