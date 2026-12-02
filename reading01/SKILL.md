---
name: evidence-pdf-parser
description: Parse scientific PDFs into page-ordered, evidence-anchored JSON with column recovery, captions/tables/formulas, coverage, and honest native/scanned/OCR status. Use for PDF reading, extraction, verification, or questions that require page-level citations.
---

# Evidence PDF Parser

Use the bundled CLI before answering scientific-PDF questions. It extracts; it does not infer unreadable content.

## Procedure

1. Read the supplied case JSON, task and actual PDF; create separate work/output directories. Do not infer content from filenames.
2. Run:

   `python3 -B scripts/parse_pdf.py --pdf ACTUAL.pdf --case-json case.json --task task.md --output output/result.json --work work`

   Add `--ocr auto` only when OCR is allowed and `tesseract` is installed. OCR is page-selective. Never use network or upload services.
3. Inspect `document.pages[].blocks`, `elements`, `coverage`, `warnings`, and `tool_trace`. The CLI maps known structural values into common `output_contract` forms (`properties`/`required`, `result_json.required_fields`, direct fields and `required_files`). Unknown semantic answer fields are `null` and make the result `partial`; they are never filled with the task or contract text. An Agent must derive those answers from anchored evidence and then preserve the exact `case_id` and requested field names.
4. Cite evidence as `p.<physical_page> block:<block_id>` or the table/caption/formula element ID. Physical page is the PDF page index, never a printed page label. Verify formulas and tables against `raw_text`/coordinates; do not repair symbols by guessing.
5. Save early. If extraction is incomplete, return `partial` or `unable`, explain why in `uncertainty` and `warnings`, and name pages needing manual inspection. Do not claim image or formula semantics that the extractor did not verify.

## Output contract

The CLI emits UTF-8 JSON with `case_id`, mapped `result`, `status`, `sources`, `uncertainty`, `changes`, `document`, `elements`, `warnings`, and `tool_trace`. Blocks have stable IDs, physical page, type, text, extraction method, and a bounding box `[x0,y0,x1,y1]` only when measured. `bbox` is in the page coordinate space reported by Poppler (top-left origin). OCR also records its measured `ocr_pixel_bbox`; it is scaled to page space only when both render-pixel and page dimensions are known. Otherwise `bbox` is `null` and `ocr_geometry_unmapped` states the boundary. Regex labels tables, captions, and formulas as candidates and keeps visual semantic verification separate. Page records distinguish `native`, `scanned_ocr`, `image_only`, `visual_only`, `blank`, and `unknown`; any un-OCRed image/visual page makes the document `partial`, even when other pages have good native text.

## Dependencies and limits

Python 3.9+ is required. Poppler `pdfinfo` and `pdftotext` enable general native extraction; `pdftoppm` enables page rendering; `pdfimages` improves image detection. `tesseract` is optional. Missing tools are reported, not hidden. OCR text, line grouping, coordinates after scaling, rotation/crop behavior, and column order remain heuristic and require visual review when exact geometry matters. Merged cells, vector-only plots, font encodings, handwritten text, and mathematical layout may require manual review. Password-protected, corrupt, or permission-restricted PDFs return an honest non-success status.

Minimal real invocation (run from this Skill directory; illustrative, not an official result):

`python3 -B scripts/parse_pdf.py --pdf paper.pdf --case-id example --output output/result.json --work work`
