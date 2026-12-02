#!/usr/bin/env python3
"""Offline, evidence-oriented PDF text/layout extraction (stdlib + local tools)."""
import argparse, json, re, shutil, subprocess, sys, tempfile
from pathlib import Path
from xml.etree import ElementTree as ET


def run(cmd, timeout=120):
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=timeout, check=False)
        return p.returncode, p.stdout, p.stderr.decode("utf-8", "replace")
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 127, b"", type(exc).__name__


def tool(name):
    return shutil.which(name)


def safe_detail(message, pdf=None, limit=160):
    """Keep diagnostics useful without persisting an input's local path."""
    text = message or ""
    if pdf is not None:
        text = text.replace(str(pdf), Path(pdf).name)
    return text[:limit]


def clean_xml(raw):
    """Remove only characters XML 1.0 forbids and neutralise bad char refs."""
    text = raw.decode("utf-8", "replace")
    positions = []
    kept = []
    for pos, char in enumerate(text):
        cp = ord(char)
        if cp in (9, 10, 13) or 0x20 <= cp <= 0xD7FF or 0xE000 <= cp <= 0xFFFD or 0x10000 <= cp <= 0x10FFFF:
            kept.append(char)
        else:
            positions.append(pos)
    text = "".join(kept)
    bad_entities = []

    def entity(match):
        token = match.group(1)
        try:
            cp = int(token[1:], 16) if token.lower().startswith("x") else int(token)
            valid = cp in (9, 10, 13) or 0x20 <= cp <= 0xD7FF or 0xE000 <= cp <= 0xFFFD or 0x10000 <= cp <= 0x10FFFF
        except ValueError:
            valid = False
        if valid:
            return match.group(0)
        bad_entities.append(match.start())
        return ""

    return re.sub(r"&#(x[0-9a-fA-F]+|[0-9]+);", entity, text), positions, bad_entities


def number(node, key):
    try:
        return float(node.attrib[key])
    except (KeyError, TypeError, ValueError):
        return None


def classify(text):
    if re.match(r"^(table|figure|fig\.)\s*\d+", text, re.I):
        return "caption_candidate"
    if "|" in text or re.search(r"\S\s{3,}\S", text):
        return "table_candidate"
    if re.search(r"(?:=|≤|≥|\+|\^\d|\([0-9]+\)$)", text):
        return "formula_candidate"
    return "text"


def line_block(line, page, serial, flow_no, block_no):
    words = []
    for word in line.iter():
        if not word.tag.endswith("word"):
            continue
        # ElementTree has already decoded XML entities.  A second HTML decode
        # would turn literal strings such as ``&amp;alpha;`` into different text.
        text = "".join(word.itertext()).strip()
        coords = tuple(number(word, k) for k in ("xMin", "yMin", "xMax", "yMax"))
        if text:
            words.append((text, coords))
    if not words:
        return None
    valid = [coords for _, coords in words if all(v is not None for v in coords)]
    bbox = None
    if len(valid) == len(words):
        bbox = [round(min(v[0] for v in valid), 2), round(min(v[1] for v in valid), 2),
                round(max(v[2] for v in valid), 2), round(max(v[3] for v in valid), 2)]
    text = " ".join(word for word, _ in words)
    return {"id": f"p{page}-b{serial}", "physical_page": page,
            "type": classify(text), "text": text, "bbox": bbox,
            "method": "native_bbox", "flow": flow_no, "layout_block": block_no,
            "visual_semantics_verified": False}


def parse_bbox(raw, warnings):
    cleaned, positions, entities = clean_xml(raw)
    if positions or entities:
        warnings.append({"code": "bbox_xml_sanitized", "removed_count": len(positions) + len(entities),
                         "character_offsets": (positions + entities)[:20], "offsets_truncated": len(positions) + len(entities) > 20})
    try:
        root = ET.fromstring(cleaned)
    except ET.ParseError as exc:
        warnings.append({"code": "bbox_xml_parse_failed", "detail": str(exc)[:160]})
        return None
    pages = []
    for page_no, page in enumerate((n for n in root.iter() if n.tag.endswith("page")), 1):
        width, height = number(page, "width"), number(page, "height")
        blocks, serial = [], 0
        flows = [n for n in list(page) if n.tag.endswith("flow")]
        for flow_no, flow in enumerate(flows, 1):
            layout_blocks = [n for n in list(flow) if n.tag.endswith("block")]
            for block_no, layout in enumerate(layout_blocks, 1):
                for line in (n for n in layout.iter() if n.tag.endswith("line")):
                    serial += 1
                    item = line_block(line, page_no, serial, flow_no, block_no)
                    if item:
                        blocks.append(item)
        pages.append({"width": width, "height": height, "blocks": blocks,
                      "bbox_checked": True})
    return pages


def page_count(pdf, warnings, trace):
    exe = tool("pdfinfo")
    trace.append({"tool": "pdfinfo", "available": bool(exe)})
    if not exe:
        return None
    rc, out, err = run([exe, str(pdf)])
    match = re.search(rb"^Pages:\s*(\d+)", out, re.M)
    if rc or not match:
        warnings.append({"code": "pdfinfo_failed", "detail": safe_detail(err, pdf, 120)})
        return None
    return int(match.group(1))


def text_fallback(exe, pdf, page_no):
    for mode in ("-layout", None):
        cmd = [exe, "-f", str(page_no), "-l", str(page_no)]
        if mode:
            cmd.append(mode)
        cmd += [str(pdf), "-"]
        rc, raw, _ = run(cmd)
        text = raw.decode("utf-8", "replace").strip("\n\r\f ")
        if rc == 0 and text:
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            return [{"id": f"p{page_no}-b{i}", "physical_page": page_no,
                     "type": classify(line), "text": line, "bbox": None,
                     "method": "native_text_fallback", "flow": None,
                     "layout_block": None, "visual_semantics_verified": False}
                    for i, line in enumerate(lines, 1)]
    return []


def extract(pdf, warnings, trace):
    exe = tool("pdftotext")
    trace.append({"tool": "pdftotext", "available": bool(exe), "mode": "bbox-layout_then_page_text"})
    count = page_count(pdf, warnings, trace)
    pages = None
    if exe:
        rc, raw, err = run([exe, "-bbox-layout", str(pdf), "-"])
        if rc == 0 and raw:
            pages = parse_bbox(raw, warnings)
        else:
            warnings.append({"code": "bbox_extract_failed", "detail": safe_detail(err, pdf, 120)})
    if pages is None:
        pages = [{"width": None, "height": None, "blocks": [], "bbox_checked": False}
                 for _ in range(count or 0)]
    elif count and len(pages) != count:
        warnings.append({"code": "bbox_page_count_mismatch", "bbox_pages": len(pages), "physical_pages": count})
        pages += [{"width": None, "height": None, "blocks": [], "bbox_checked": False}
                  for _ in range(max(0, count - len(pages)))]
        pages = pages[:count]
    for page_no, page in enumerate(pages, 1):
        missing_coords = any(block["bbox"] is None for block in page["blocks"])
        if exe and (not page["blocks"] or missing_coords or not page["bbox_checked"]):
            fallback = text_fallback(exe, pdf, page_no)
            if fallback and (not page["blocks"] or missing_coords):
                page["blocks"] = fallback
                page["fallback_reason"] = "empty_or_incomplete_bbox"
    return pages


def pgm_ink_ratio(path):
    data = path.read_bytes()
    match = re.match(rb"P5\s+(?:#.*\s+)*(\d+)\s+(\d+)\s+(\d+)\s", data)
    if not match or int(match.group(3)) > 255:
        return None
    pixels = data[match.end():]
    return sum(value < int(match.group(3)) - 8 for value in pixels) / len(pixels) if pixels else None


def pgm_size(path):
    """Return rendered pixel dimensions without depending on an image library."""
    match = re.match(rb"P5\s+(?:#.*\s+)*(\d+)\s+(\d+)\s+(\d+)\s", path.read_bytes())
    return (int(match.group(1)), int(match.group(2))) if match else (None, None)


def render(pdf, pages, work, trace, warnings):
    exe = tool("pdftoppm")
    trace.append({"tool": "pdftoppm", "available": bool(exe)})
    if not exe:
        warnings.append({"code": "render_unavailable"})
        return
    for page_no, page in enumerate(pages, 1):
        prefix = work / f"page-{page_no}"
        rc, _, err = run([exe, "-f", str(page_no), "-l", str(page_no), "-r", "72",
                          "-gray", "-singlefile", str(pdf), str(prefix)])
        image = prefix.with_suffix(".pgm")
        page["rendered"] = rc == 0 and image.is_file()
        page["visual_ink_ratio"] = round(pgm_ink_ratio(image), 6) if page["rendered"] else None
        pixel_width, pixel_height = pgm_size(image) if page["rendered"] else (None, None)
        page["render"] = {"pixel_width": pixel_width, "pixel_height": pixel_height,
                          "dpi": 72, "coordinate_space": "render_pixels"}
        if rc:
            warnings.append({"code": "page_render_failed", "page": page_no, "detail": safe_detail(err, pdf, 100)})


def image_object_counts(pdf, page_total, trace, warnings):
    """Return per-page image-object counts; None means the evidence is unavailable."""
    exe = tool("pdfimages")
    trace.append({"tool": "pdfimages", "available": bool(exe), "mode": "list"})
    if not exe:
        return [None] * page_total
    rc, raw, err = run([exe, "-list", str(pdf)])
    if rc:
        warnings.append({"code": "image_object_check_failed", "detail": safe_detail(err, pdf, 100)})
        return [None] * page_total
    counts = [0] * page_total
    for line in raw.decode("utf-8", "replace").splitlines():
        match = re.match(r"\s*(\d+)\s+\d+\s+", line)
        if match and 1 <= int(match.group(1)) <= page_total:
            counts[int(match.group(1)) - 1] += 1
    return counts


def selective_ocr(pages, work, requested, trace, warnings):
    exe = tool("tesseract")
    trace.append({"tool": "tesseract", "available": bool(exe), "requested": requested})
    if requested != "auto":
        return
    for page_no, page in enumerate(pages, 1):
        image = work / f"page-{page_no}.pgm"
        if page["blocks"] or not page.get("rendered") or not exe:
            continue
        rc, raw, err = run([exe, str(image), "stdout", "tsv"])
        if rc:
            warnings.append({"code": "ocr_failed", "page": page_no, "detail": safe_detail(err, image, 100)})
            continue
        grouped = {}
        for row in raw.decode("utf-8", "replace").splitlines()[1:]:
            cols = row.split("\t")
            if len(cols) < 12 or not cols[11].strip():
                continue
            try:
                x, y, width, height = map(float, cols[6:10])
            except ValueError:
                continue
            # The first four IDs locate a line; the fifth locates a word within it.
            line_key = tuple(cols[1:5])
            grouped.setdefault(line_key, []).append((cols[11].strip(), (x, y, x + width, y + height)))
        if grouped:
            blocks = []
            render_meta = page.get("render", {})
            pixel_width, pixel_height = render_meta.get("pixel_width"), render_meta.get("pixel_height")
            can_map = bool(page.get("width") and page.get("height") and pixel_width and pixel_height)
            if not can_map:
                warnings.append({"code": "ocr_geometry_unmapped", "page": page_no,
                                 "detail": "OCR text is retained, but render-pixel boxes cannot be mapped to PDF page coordinates."})
            for serial, line_words in enumerate(grouped.values(), 1):
                text = " ".join(item[0] for item in line_words)
                coords = [item[1] for item in line_words]
                pixel_bbox = [min(v[0] for v in coords), min(v[1] for v in coords),
                              max(v[2] for v in coords), max(v[3] for v in coords)]
                bbox = ([round(pixel_bbox[0] * page["width"] / pixel_width, 2),
                         round(pixel_bbox[1] * page["height"] / pixel_height, 2),
                         round(pixel_bbox[2] * page["width"] / pixel_width, 2),
                         round(pixel_bbox[3] * page["height"] / pixel_height, 2)]
                        if can_map else None)
                blocks.append({"id": f"p{page_no}-b{serial}", "physical_page": page_no,
                               "type": classify(text), "text": text,
                               "bbox": bbox,
                               "bbox_coordinate_space": "pdf_page" if can_map else None,
                               "ocr_pixel_bbox": [round(v, 2) for v in pixel_bbox],
                               "ocr_pixel_coordinate_space": "render_pixels",
                               "method": "ocr", "flow": None, "layout_block": None,
                               "visual_semantics_verified": False})
            page["blocks"] = blocks


def field_name(item):
    if isinstance(item, str):
        return item
    if isinstance(item, dict):
        for key in ("name", "field", "key"):
            if isinstance(item.get(key), str):
                return item[key]
    return None


def contract_fields(contract):
    if not isinstance(contract, dict):
        return [], []
    required_files = contract.get("required_files", [])
    if isinstance(contract.get("result_json"), dict):
        node = contract["result_json"]
        fields = node.get("required_fields", node.get("required", []))
    else:
        fields = contract.get("required_fields", contract.get("required", []))
    if not fields and isinstance(contract.get("properties"), dict):
        fields = list(contract["properties"])
    if not fields:
        reserved = {"properties", "required", "required_fields", "required_files", "result_json"}
        fields = [key for key in contract if key not in reserved]
    if isinstance(fields, str):
        fields = [fields]
    fields = [name for name in (field_name(item) for item in fields if isinstance(fields, list)) if name]
    return fields, required_files if isinstance(required_files, list) else []


def requested_schema(contract, field):
    node = contract.get("result_json", contract) if isinstance(contract, dict) else {}
    properties = node.get("properties", {}) if isinstance(node, dict) else {}
    return properties.get(field, {}) if isinstance(properties, dict) else {}


def type_matches(value, schema):
    expected = schema.get("type") if isinstance(schema, dict) else None
    checks = {"object": lambda v: isinstance(v, dict), "array": lambda v: isinstance(v, list),
              "string": lambda v: isinstance(v, str), "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
              "integer": lambda v: isinstance(v, int) and not isinstance(v, bool), "boolean": lambda v: isinstance(v, bool),
              "null": lambda v: v is None}
    return expected not in checks or checks[expected](value)


def map_contract(contract, known):
    fields, files = contract_fields(contract)
    aliases = {"case_id": known.get("case_id"), "changes": known.get("changes"),
               "pages": known["document"]["pages"], "document": known["document"],
               "sources": known["sources"], "anchors": known["sources"],
               "elements": known["elements"], "status": known["status"],
               "warnings": known["warnings"], "uncertainty": known["uncertainty"],
               "extraction_summary": known["extraction_summary"]}
    mapped, unmet = {}, []
    for field in fields:
        if field in aliases and type_matches(aliases[field], requested_schema(contract, field)):
            mapped[field] = aliases[field]
        elif field in aliases:
            mapped[field] = None
            unmet.append(str(field))
        elif field == "result":
            mapped[field] = {"extraction_summary": known["extraction_summary"]}
        else:
            mapped[field] = None
            unmet.append(str(field))
    missing_files = [str(name) for name in files if Path(str(name)).name != "result.json"]
    return mapped, unmet, missing_files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", required=True); parser.add_argument("--output", required=True)
    parser.add_argument("--work", required=True); parser.add_argument("--case-json")
    parser.add_argument("--case-id"); parser.add_argument("--task"); parser.add_argument("--ocr", choices=["off", "auto"], default="off")
    args = parser.parse_args()
    pdf, output, work = Path(args.pdf), Path(args.output), Path(args.work)
    output.parent.mkdir(parents=True, exist_ok=True); work.mkdir(parents=True, exist_ok=True)
    case = {}
    if args.case_json:
        try:
            case = json.loads(Path(args.case_json).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            case = {}
    case_id = case.get("case_id") or args.case_id
    warnings, trace = [], []
    if not pdf.is_file():
        result = {"case_id": case_id, "status": "unable", "result": {}, "sources": [],
                  "uncertainty": ["PDF file missing"], "changes": [],
                  "document": {"input": pdf.name, "pages": []}, "elements": [],
                  "warnings": [{"code": "pdf_missing"}], "tool_trace": []}
        output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return 2
    pages = extract(pdf, warnings, trace)
    render(pdf, pages, work, trace, warnings)
    selective_ocr(pages, work, args.ocr, trace, warnings)
    image_counts = image_object_counts(pdf, len(pages), trace, warnings)
    sources, elements = [], []
    for page_no, page in enumerate(pages, 1):
        blocks = page["blocks"]
        has_native = bool(blocks)
        rendered, ink = page.get("rendered", False), page.get("visual_ink_ratio")
        if has_native:
            state = "scanned_ocr" if all(b["method"] == "ocr" for b in blocks) else "native"
        elif rendered and ink is not None and ink < 0.0001:
            state = "blank"
        elif rendered and image_counts[page_no - 1]:
            state = "image_only"
        elif rendered and ink is not None:
            state = "visual_only"
        else:
            state = "unknown"
        measured_geometry = bool(blocks) and all(b["bbox"] is not None for b in blocks)
        area = page["width"] * page["height"] if measured_geometry and page["width"] and page["height"] else None
        covered = sum((b["bbox"][2]-b["bbox"][0]) * (b["bbox"][3]-b["bbox"][1])
                      for b in blocks if b["bbox"] is not None)
        ratio = round(min(1, covered / area), 6) if area else None
        page.update({"physical_page": page_no, "page_type": state,
                     "coverage": {"text_bbox_ratio": ratio, "visual_render_available": rendered,
                                  "visual_ink_ratio": ink, "geometry_area": area,
                                  "image_object_count": image_counts[page_no - 1],
                                  "visual_semantics_verified": False,
                                  "limitation": "Render ink locates visual coverage only; it does not identify visual semantics."}})
        for block in blocks:
            source = {"anchor": f"p.{page_no} block:{block['id']}", "page": page_no,
                      "bbox": block["bbox"], "text": block["text"], "method": block["method"]}
            sources.append(source)
            if block["type"] != "text":
                elements.append({"id": f"e{len(elements)+1}", **block, "attachment": None})
    summary = {"pages": len(pages), "blocks": sum(len(p["blocks"]) for p in pages),
               "elements": len(elements), "anchors": len(sources)}
    uncertain_pages = [p["physical_page"] for p in pages if p["page_type"] in ("unknown", "visual_only", "image_only")]
    uncertainty = ([{"code": "unread_pages", "pages": uncertain_pages,
                     "detail": "Pages have no extracted text; visual content was not interpreted."}] if uncertain_pages else [])
    status = "success" if pages and sources and not uncertain_pages else ("partial" if pages else "unable")
    document = {"input": pdf.name, "physical_page_order": list(range(1, len(pages)+1)), "pages": pages}
    changes = ["Extracted editable page/line structure with source anchors"]
    known = {"case_id": case_id, "changes": changes, "document": document, "sources": sources,
             "elements": elements, "status": status, "warnings": warnings,
             "uncertainty": uncertainty, "extraction_summary": summary}
    contract_result, unmet, missing_files = map_contract(case.get("output_contract"), known)
    if unmet or missing_files:
        if status != "unable":
            status = "partial"
        uncertainty.append({"code": "contract_unmet", "fields": unmet, "required_files": missing_files,
                            "detail": "Structural extraction is available; semantic answers require an Agent to derive them from anchored evidence."})
    # Re-map status only after contract evaluation so requested status is never stale.
    known["status"] = status
    contract_result, _, _ = map_contract(case.get("output_contract"), known)
    result = {"case_id": case_id, "status": status,
              "result": contract_result or {"extraction_summary": summary}, "sources": sources,
              "uncertainty": uncertainty, "changes": changes,
              "document": document, "elements": elements, "warnings": warnings, "tool_trace": trace}
    # Contract fields are also addressable by their original top-level names.
    # Canonical core fields win, and nested ``result`` is never self-inserted.
    for field, value in contract_result.items():
        if field != "result" and field not in result:
            result[field] = value
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if status != "unable" else 2


if __name__ == "__main__":
    sys.exit(main())
