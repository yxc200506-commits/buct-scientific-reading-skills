---
name: anchored-scientific-translation
description: Translate English or Chinese scientific materials into auditable bilingual aligned segments, preserving negation, hedges, anchored quantity-unit-comparator assignments, labels, equations, citations, and the caller's output contract; use for papers, excerpts, captions, tables, and scientific translation QA.
---

# Anchored scientific translation

Produce a faithful translation, not a summary. Read the actual files supplied with the case. Treat `task.md`, `/input/case.json`, and the supplied material as the only factual authority; a filename or domain label is not evidence.

## Runtime procedure

1. Work under `/app/work`. Inspect `/input/case.json` and `task.md`, then enumerate only the material paths they provide. Never infer missing text. For PDFs, extract the real text and visually inspect pages when extraction order, equations, columns, tables, or captions are ambiguous.
2. Copy `case_id` exactly. Record every field in `output_contract` before drafting. The final `/app/output/result.json` must retain every original contract field, even when its value is `null`, empty, or an honest partial result.
3. Define the requested range. For multi-paragraph work, make a small, original-ordered source inventory as a working artifact separate from aligned output: one stable `source_id`, kind, and exact source span per heading, paragraph/sentence, list item, caption, table cell/row, equation, footnote, or reference in scope. IDs such as `p003.par02.s01` or `p004.fig2.cap` must identify unique spans; if an imported ID repeats ambiguously, refine it before deciding coverage rather than treating a valid translation as failed. This inventory is QA evidence, not a new mandatory final-contract field.
4. Segment at source sentence or indivisible table/equation boundaries. Do not merge non-adjacent source spans. When a sentence crosses a page or column, use one segment ID and record both locations. Preserve the literal source span in each record.
5. Build a small case-specific glossary before translation. Each entry has source term, locked target term, variants rejected, first evidence location, and optional note. Apply it to titles, body, captions, tables, and conclusions. When the source first defines an acronym and supplied bilingual terminology must be locked, optionally record `locked_definition` with literal source expansion/acronym and target expansion/acronym on that inventory span. Literal presence is auditable evidence only; generic regex cannot prove semantic adequacy. Do not force a glossary term where the source sense differs.
6. Translate each segment with its immediate predecessor/successor and relevant glossary entries in view. Prefer concise scientific wording. Preserve logical scope and attachment before improving fluency:
   - keep `not/no/without/未/不/无` attached to the same predicate or quantity;
   - retain hedge strength (`may/可能`, `suggest/提示`, `approximately/约`) and do not turn it into certainty;
   - bind each comparator, number, range, uncertainty, exponent, and unit to its local subject/arm/condition;
   - preserve labels, chemical symbols, equations, equation numbers, figure/table labels, citations, and placeholders verbatim unless the task explicitly asks to translate a label;
   - keep causal, concessive, conditional, and contrast relations explicit.
7. For every aligned segment, emit: `segment_id`, source location, exact source, target, glossary terms used, protected tokens, notes, and confidence (`high`, `medium`, or `low`) with a concrete reason for anything below high.
8. Verify locally, never from a global bag of numbers. Create one fact tuple per clause: `(anchor, condition, comparator, quantity, unit, polarity, hedge)`. Compare the source tuple with its corresponding target tuple. Two arms exchanging `5 mm` and `8 mm` is an error even though both sides contain the same tokens. Run the bundled helper where applicable:

   ```sh
   PYTHONDONTWRITEBYTECODE=1 python3 /skills/weekly-skill/scripts/check_anchors.py check /app/work/aligned.json
   ```

   The input format is documented in `resources/example.json`. The helper is diagnostic: review its findings against the source and do not silently rewrite text based only on regex output.
9. Run a coverage pass against the separate source inventory and a separate integrity pass for glossary consistency, polarity/hedges, tuple assignments, citations, labels, equations, and placeholders. For multi-paragraph work, give each aligned record its unique `source_id`, pass `source_inventory` beside `segments` to the helper, and resolve every missing, duplicate, unknown, untracked, out-of-order, span-mismatched, or definition finding before `success`. A caption or negative result is not optional. Explicitly intended reordering or spanning still requires documented human review; it is not an automatic pass. Legacy single-segment files may omit the inventory. Record changes as `segment_id`, before, after, reason, and evidence location.
10. Save useful editable artifacts early under `/app/output` (for example `bilingual.md`, `glossary.json`, `qa.json`) and finish `result.json`. Use only fields permitted by the contract for the primary result; place extra detail in a contract-supported artifact or evidence field.

## Status and human review

Use `success` only when the requested range is inventoried, translated, aligned, and checked. Use `partial` when some pages or structures are readable and others are not; identify exact missing segment/page/table ranges and keep completed work. Use `unable_to_determine` when no reliable source content can be recovered. Use `refused` only for an actual policy or authorization reason, not a parsing failure.

Require human review for unreadable scans; uncertain OCR; multi-column order ambiguity; equations or tables available only as unclear images; pronouns with multiple plausible antecedents; novel terminology without contextual support; scope that remains syntactically ambiguous; or any helper `warning` that cannot be resolved from the supplied material. Mark unresolved text `[需人工复核：原因]`; do not guess.

## Output quality rules

- Answer questions as well as translating when `task.md` requests them, and cite the aligned segment IDs that support each answer.
- State `not reported` for absent facts and `cannot determine` for facts blocked by source quality. A conflict must name both locations.
- Keep prose compact: one claim per sentence, avoid ornamental synonyms, and do not repeat the source as a paraphrased explanation.
- Do not claim benchmark gains, hidden-case access, or test results. Do not include prepared official answers.
- The helper checks textual invariants, not translation adequacy, coreference, OCR accuracy, or scientific truth. Its clean result is not proof of a correct translation.

## Bundled resources

- `scripts/check_anchors.py`: standard-library JSON checker; deterministic exit codes 0 (pass), 1 (findings), 2 (invalid input).
- `resources/example.json`: synthetic benign optics/materials input, not a formal case answer.
- `tests/test_check_anchors.py`: runnable regression tests, including equal-inventory arm swaps and documented limitations.
- `README.md`: concise Chinese usage notes.
