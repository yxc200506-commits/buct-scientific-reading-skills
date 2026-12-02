import importlib.util, json, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("parse_pdf", ROOT / "scripts/parse_pdf.py")
PARSER = importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(PARSER)


class ParserUnitTest(unittest.TestCase):
    def test_bad_xml_char_and_numeric_entity_are_measured(self):
        raw = b'<doc><page width="10" height="10"><flow><block><line><word xMin="1" yMin="2" xMax="3" yMax="4">A\x01&#1;B</word></line></block></flow></page></doc>'
        warnings = []; pages = PARSER.parse_bbox(raw, warnings)
        self.assertEqual(pages[0]["blocks"][0]["text"], "AB")
        self.assertEqual(warnings[0]["removed_count"], 2)
        self.assertEqual(len(warnings[0]["character_offsets"]), 2)

    def test_non_bmp_xml_text_and_literal_entity_text_are_preserved(self):
        raw = '<doc><page width="10" height="10"><flow><block><line><word xMin="1" yMin="2" xMax="3" yMax="4">𝜀&amp;amp;alpha;𠮷</word></line></block></flow></page></doc>'.encode()
        warnings = []; pages = PARSER.parse_bbox(raw, warnings)
        self.assertEqual(pages[0]["blocks"][0]["text"], "𝜀&amp;alpha;𠮷")
        self.assertEqual(warnings, [])

    def test_real_layout_lines_keep_single_and_two_column_boundaries(self):
        raw = b'''<doc><page width="600" height="800"><flow><block>
        <line><word xMin="30" yMin="20" xMax="570" yMax="30">wide</word><word xMin="571" yMin="20" xMax="590" yMax="30">line</word></line>
        <line><word xMin="30" yMin="50" xMax="80" yMax="60">left</word></line></block></flow>
        <flow><block><line><word xMin="330" yMin="50" xMax="390" yMax="60">right</word></line></block></flow></page></doc>'''
        blocks = PARSER.parse_bbox(raw, [])[0]["blocks"]
        self.assertEqual([b["text"] for b in blocks], ["wide line", "left", "right"])
        self.assertEqual([(b["flow"], b["layout_block"]) for b in blocks], [(1, 1), (1, 1), (2, 1)])

    def test_page_text_fallback_has_no_coordinates(self):
        with mock.patch.object(PARSER, "run", return_value=(0, b"first line\nsecond line\n", "")):
            blocks = PARSER.text_fallback("pdftotext", Path("sample.pdf"), 2)
        self.assertEqual(len(blocks), 2); self.assertTrue(all(b["bbox"] is None for b in blocks))

    def test_ocr_pixel_bbox_is_mapped_to_pdf_page_space(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory); (directory/"page-1.pgm").write_bytes(b"P5\n1200 1600\n255\n" + bytes(1200*1600))
            pages = [{"width": 600.0, "height": 800.0, "blocks": [], "rendered": True,
                      "render": {"pixel_width": 1200, "pixel_height": 1600}}]
            tsv = b"level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n5\t1\t1\t1\t1\t1\t200\t400\t400\t200\t99\tGROUND\n"
            with mock.patch.object(PARSER, "tool", return_value="tesseract"), mock.patch.object(PARSER, "run", return_value=(0, tsv, "")):
                PARSER.selective_ocr(pages, directory, "auto", [], [])
            block = pages[0]["blocks"][0]
            self.assertEqual(block["ocr_pixel_bbox"], [200.0, 400.0, 600.0, 600.0])
            self.assertEqual(block["bbox"], [100.0, 200.0, 300.0, 300.0])
            self.assertEqual(block["bbox_coordinate_space"], "pdf_page")

    def test_ocr_groups_words_in_the_same_line_only(self):
        pages = [{"width": 100, "height": 100, "blocks": [], "rendered": True,
                  "render": {"pixel_width": 100, "pixel_height": 100}}]
        raw = b"h\n5\t1\t1\t1\t1\t1\t2\t2\t12\t6\t99\tHelium\n5\t1\t1\t1\t1\t2\t16\t2\t9\t6\t99\tcamera\n5\t1\t1\t1\t2\t1\t2\t15\t14\t6\t99\tOptics\n"
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(PARSER, "tool", return_value="tesseract"), mock.patch.object(PARSER, "run", return_value=(0, raw, "")):
            PARSER.selective_ocr(pages, Path(folder), "auto", [], [])
        blocks = pages[0]["blocks"]
        self.assertEqual([b["text"] for b in blocks], ["Helium camera", "Optics"])
        self.assertEqual(blocks[0]["bbox"], [2, 2, 25, 8])

    def test_ocr_text_survives_when_geometry_cannot_be_mapped(self):
        pages = [{"width": None, "height": None, "blocks": [], "rendered": True, "render": {}}]
        tsv = b"h\n5\t1\t1\t1\t1\t1\t10\t20\t30\t40\t99\tTEXT\n"; warnings = []
        with tempfile.TemporaryDirectory() as directory, mock.patch.object(PARSER, "tool", return_value="tesseract"), mock.patch.object(PARSER, "run", return_value=(0, tsv, "")):
            PARSER.selective_ocr(pages, Path(directory), "auto", [], warnings)
        self.assertEqual(pages[0]["blocks"][0]["text"], "TEXT")
        self.assertIsNone(pages[0]["blocks"][0]["bbox"])
        self.assertEqual(warnings[0]["code"], "ocr_geometry_unmapped")

    def test_no_tools_produces_no_pages_not_fake_blank(self):
        with mock.patch.object(PARSER, "tool", return_value=None):
            warnings, trace = [], []
            self.assertEqual(PARSER.extract(Path("sample.pdf"), warnings, trace), [])
        self.assertFalse(any("blank" in str(item) for item in warnings))

    def test_contract_mapping_unknown_is_explicit_and_no_input_leak(self):
        known = {"case_id": "c-1", "changes": ["kept"], "document": {"pages": []}, "sources": [], "elements": [], "status": "partial",
                 "warnings": [], "uncertainty": [], "extraction_summary": {"pages": 0}}
        mapped, unmet, files = PARSER.map_contract(
            {"properties": {"answer": {}, "pages": {}}, "required": ["answer", "pages"],
             "required_files": ["result.json", "answer.md"]}, known)
        self.assertIsNone(mapped["answer"]); self.assertEqual(unmet, ["answer"])
        self.assertEqual(files, ["answer.md"]); self.assertNotIn("properties", mapped)

    def test_contract_accepts_field_objects_and_checks_requested_types(self):
        known = {"case_id": "c-1", "changes": [], "document": {"pages": []}, "sources": [], "elements": [],
                 "status": "success", "warnings": [], "uncertainty": [], "extraction_summary": {"pages": 0}}
        contract = {"result_json": {"required_fields": ["case_id", {"name": "pages"}, {"field": "mystery"}],
                                    "properties": {"case_id": {"type": "array"}, "pages": {"type": "array"}}}}
        mapped, unmet, _ = PARSER.map_contract(contract, known)
        self.assertEqual(mapped, {"case_id": None, "pages": [], "mystery": None})
        self.assertEqual(unmet, ["case_id", "mystery"])


class WorkflowTest(unittest.TestCase):
    def test_mixed_native_and_unread_image_page_is_partial(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory); pdf = directory/"mixed.pdf"; out = directory/"result.json"
            subprocess.run([sys.executable, "-B", str(ROOT/"scripts/make_fixture.py"), "--kind", "mixed", "--output", str(pdf)], check=True)
            proc = subprocess.run([sys.executable, "-B", str(ROOT/"scripts/parse_pdf.py"), "--pdf", str(pdf),
                                   "--case-id", "mixed-pages", "--output", str(out), "--work", str(directory/"work")])
            result = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(proc.returncode, 0)
            self.assertEqual([p["page_type"] for p in result["document"]["pages"]], ["native", "image_only"])
            self.assertEqual(result["status"], "partial")
            self.assertEqual(result["uncertainty"][0]["pages"], [2])
            self.assertTrue(result["document"]["pages"][0]["blocks"])

    def test_fixture_general_poppler_path_and_order(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory); pdf = directory/"fixture.pdf"; out = directory/"result.json"
            subprocess.run([sys.executable, "-B", str(ROOT/"scripts/make_fixture.py"), "--output", str(pdf)], check=True)
            subprocess.run([sys.executable, "-B", str(ROOT/"scripts/parse_pdf.py"), "--pdf", str(pdf),
                            "--case-id", "synthetic-1", "--output", str(out), "--work", str(directory/"work")], check=True)
            result = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(result["case_id"], "synthetic-1")
            self.assertEqual(result["document"]["input"], "fixture.pdf")
            self.assertEqual(result["document"]["physical_page_order"], [1, 2, 3])
            self.assertTrue(result["sources"])
            self.assertTrue(any(e["type"] == "formula_candidate" for e in result["elements"]))
            self.assertNotIn("fixture_literal_fallback", str(result["tool_trace"]))
            if result["document"]["pages"][1].get("rendered"):
                self.assertEqual(result["document"]["pages"][1]["page_type"], "blank")
                self.assertEqual(result["document"]["pages"][2]["page_type"], "visual_only")
                self.assertIsNone(result["document"]["pages"][2]["coverage"]["geometry_area"])

    def test_mixed_contract_fields_are_top_level_and_status_is_current(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory); pdf = directory/"fixture.pdf"; out = directory/"result.json"; case = directory/"case.json"
            subprocess.run([sys.executable, "-B", str(ROOT/"scripts/make_fixture.py"), "--output", str(pdf)], check=True)
            case.write_text(json.dumps({"case_id": "mixed-1", "output_contract": {"result_json": {
                "required_fields": ["case_id", "pages", "unknown_answer", "status"]}}}))
            subprocess.run([sys.executable, "-B", str(ROOT/"scripts/parse_pdf.py"), "--pdf", str(pdf),
                            "--case-json", str(case), "--output", str(out), "--work", str(directory/"work")], check=True)
            result = json.loads(out.read_text())
            self.assertEqual(result["case_id"], result["result"]["case_id"])
            self.assertEqual(result["pages"], result["document"]["pages"])
            self.assertEqual(result["status"], result["result"]["status"])
            unmet = next(item for item in result["uncertainty"] if item.get("code") == "contract_unmet")
            self.assertEqual(unmet["fields"], ["unknown_answer"])

    def test_missing_pdf_is_honest_and_basename_only(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory); out = directory/"r.json"
            proc = subprocess.run([sys.executable, "-B", str(ROOT/"scripts/parse_pdf.py"), "--pdf", str(directory/"none.pdf"),
                                   "--output", str(out), "--work", str(directory/"w")])
            result = json.loads(out.read_text())
            self.assertNotEqual(proc.returncode, 0); self.assertEqual(result["status"], "unable")
            self.assertEqual(result["document"]["input"], "none.pdf")


if __name__ == "__main__":
    unittest.main()
