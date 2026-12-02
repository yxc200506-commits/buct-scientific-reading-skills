#!/usr/bin/env python3
"""Deterministic checks for aligned scientific segments and optional source coverage."""

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

UNITS = r"%|nm|μm|um|mm|cm|mW|MW|W|kW|mA|A|mV|V|K|°C|Pa|kPa|MPa|GPa|Hz|kHz|MHz|GHz|s|ms|μs|us|min|h|mol|mmol|μmol|umol|g|mg|μg|ug|kg|mL|ml|L"
SYMBOL_BOUND = r"[<>≤≥~≈]"
NUMBER_UNIT = rf"[-+]?\d+(?:\.\d+)?(?:\s*[–-]\s*\d+(?:\.\d+)?)?(?:\s*±\s*\d+(?:\.\d+)?)?\s*(?:{UNITS})"
QTY = re.compile(rf"(?<![\w.])(?P<bound>{SYMBOL_BOUND}\s*)?(?P<value>{NUMBER_UNIT})(?=$|[\s,.;:，。；：)\]）])")
VERBAL_EN = re.compile(
    r"\b(?P<bound>at\s+least|at\s+most|(?:no|not)\s+(?:less|fewer|more|greater)\s+than|"
    r"less\s+than|fewer\s+than|below|under|more\s+than|greater\s+than|above|over)"
    r"\s+(?P<value>" + NUMBER_UNIT + r")",
    re.I,
)
# Conservative exception for prepositional operating conditions.  A bare
# ``under <quantity>`` remains a bound; only an immediately following noun
# that conventionally names an applied condition changes ``under`` to "at".
# Unsupported or partitive syntax (for example, ``under 1 mW of power``) is
# deliberately left as a bound so that ambiguous wording still gets review.
OPERATING_CONDITION_AFTER_QTY = re.compile(
    r"\s+(?:illumination|irradiation|bias|load)\b",
    re.I,
)
VERBAL_ZH = re.compile(r"(?P<bound>不少于|不低于|至少|不超过|至多|小于|低于|大于|高于)(?:为)?(?P<value>\s*" + NUMBER_UNIT + r")")
REF = re.compile(r"\[(?:\d+(?:\s*[-,]\s*\d+)*)\]|\b(?:Eq\.|Equation|Fig\.|Figure|Table)\s*\d+[A-Za-z]?", re.I)
PLACEHOLDER = re.compile(r"<(?:(?:EQ|REF|CITE|FIG|TABLE)[_:.-][^<>]+)>|\{\{(?:(?:eq|ref|cite|fig|table)):[^{}]+\}\}", re.I)
NEG_EN = re.compile(r"\b(?:not|no|neither|without|failed\s+to)\b", re.I)
NEG_ZH = re.compile(r"(?:未|不|无|并非|没有)")
HEDGE_EN = re.compile(r"\b(?:may|might|could|suggests?|approximately|about|likely|possibly)\b", re.I)
HEDGE_ZH = re.compile(r"(?:可能|或许|提示|表明|约|大概|似乎)")

BOUND_MAP = {
    "<": "<", "≤": "<=", ">": ">", "≥": ">=", "~": "~", "≈": "~",
    "at least": ">=", "no less than": ">=", "not less than": ">=", "no fewer than": ">=", "not fewer than": ">=",
    "不少于": ">=", "不低于": ">=", "至少": ">=",
    "at most": "<=", "no more than": "<=", "not more than": "<=", "no greater than": "<=", "not greater than": "<=",
    "不超过": "<=", "至多": "<=",
    "less than": "<", "fewer than": "<", "below": "<", "under": "<", "小于": "<", "低于": "<",
    "more than": ">", "greater than": ">", "above": ">", "over": ">", "大于": ">", "高于": ">",
}


def norm_value(value):
    """Normalize spacing and ASCII micro spellings, preserving case-sensitive prefixes."""
    return re.sub(r"\s+", "", value).replace("um", "μm").replace("ug", "μg").replace("us", "μs")


def quantities(text):
    hits = []
    occupied = []
    for pattern in (VERBAL_EN, VERBAL_ZH):
        for match in pattern.finditer(text):
            bound = re.sub(r"\s+", " ", match.group("bound").strip().lower())
            mapped_bound = BOUND_MAP[bound]
            if (pattern is VERBAL_EN and bound == "under"
                    and OPERATING_CONDITION_AFTER_QTY.match(text, match.end())):
                mapped_bound = ""
            hits.append((match.start(), mapped_bound + norm_value(match.group("value"))))
            occupied.append(match.span())
    for match in QTY.finditer(text):
        if any(start <= match.start() and match.end() <= end for start, end in occupied):
            continue
        raw_bound = (match.group("bound") or "").strip()
        hits.append((match.start(), BOUND_MAP.get(raw_bound, raw_bound) + norm_value(match.group("value"))))
    return [value for _, value in sorted(hits)]


def clauses(text):
    """Split at a full stop unless it is the internal point of a decimal."""
    return re.split(r"\.(?!\d)|[;；。]|\bwhereas\b|\bwhile\b|而|但", text, flags=re.I)


def has_negation(text, language):
    """Ignore only complete numeric-bound phrases when checking negation."""
    bound_pattern = VERBAL_EN if language == "en" else VERBAL_ZH
    neg_pattern = NEG_EN if language == "en" else NEG_ZH
    without_bounds = bound_pattern.sub(lambda match: match.group("value"), text)
    return bool(neg_pattern.search(without_bounds))


def local_quantities(text, anchor):
    positions = [m.start() for m in re.finditer(re.escape(anchor), text, re.I)]
    if len(positions) != 1:
        return None
    for clause in clauses(text):
        if re.search(re.escape(anchor), clause, re.I):
            return quantities(clause)
    return []


def check_segment(seg):
    sid = seg.get("segment_id", "<missing>")
    src, tgt = seg.get("source", ""), seg.get("target", "")
    findings = []
    if not sid or not isinstance(src, str) or not isinstance(tgt, str) or not src or not tgt:
        return [{"segment_id": sid, "kind": "invalid_segment", "detail": "segment_id, source, and target must be non-empty strings"}]
    if sorted(quantities(src)) != sorted(quantities(tgt)):
        findings.append({"segment_id": sid, "kind": "quantity_inventory", "detail": "quantity-unit-bound inventory differs"})
    if sorted(x.lower() for x in REF.findall(src)) != sorted(x.lower() for x in REF.findall(tgt)):
        findings.append({"segment_id": sid, "kind": "protected_reference", "detail": "equation/figure/table/citation token differs"})
    if sorted(x.lower() for x in PLACEHOLDER.findall(src)) != sorted(x.lower() for x in PLACEHOLDER.findall(tgt)):
        findings.append({"segment_id": sid, "kind": "protected_placeholder", "detail": "equation/reference placeholder differs"})
    source_lang = seg.get("source_lang", "en").lower()
    src_neg = has_negation(src, source_lang)
    tgt_neg = has_negation(tgt, "zh" if source_lang == "en" else "en")
    if src_neg != tgt_neg:
        findings.append({"segment_id": sid, "kind": "negation_presence", "detail": "negation presence differs; inspect scope manually"})
    src_hedge = bool((HEDGE_EN if source_lang == "en" else HEDGE_ZH).search(src))
    tgt_hedge = bool((HEDGE_ZH if source_lang == "en" else HEDGE_EN).search(tgt))
    if src_hedge != tgt_hedge:
        findings.append({"segment_id": sid, "kind": "hedge_presence", "detail": "hedge presence differs; inspect strength and scope manually"})
    for pair in seg.get("pairs", []):
        sa, ta = pair.get("source_anchor", ""), pair.get("target_anchor", "")
        sq, tq = local_quantities(src, sa), local_quantities(tgt, ta)
        if sq is None or tq is None:
            findings.append({"segment_id": sid, "kind": "ambiguous_anchor", "detail": f"anchor must occur once: {sa!r} / {ta!r}"})
        elif sq != tq:
            findings.append({"segment_id": sid, "kind": "anchored_assignment", "detail": f"{sa!r}->{ta!r}: {sq} != {tq}"})
    return findings


def check_coverage(data):
    """Validate an opt-in, original-ordered inventory without changing legacy input."""
    if "source_inventory" not in data:
        return []
    inventory = data["source_inventory"]
    if not isinstance(inventory, list):
        raise ValueError("top-level 'source_inventory' must be a list when supplied")
    findings, by_id = [], defaultdict(list)
    for pos, item in enumerate(inventory):
        if not isinstance(item, dict) or not isinstance(item.get("source_id"), str) or not item.get("source_id") or not isinstance(item.get("source"), str) or not item.get("source"):
            findings.append({"segment_id": "<inventory>", "kind": "invalid_inventory_item", "detail": f"item {pos} needs non-empty source_id and exact source"})
            continue
        by_id[item["source_id"]].append(item)
    ambiguous = {sid for sid, items in by_id.items() if len(items) != 1}
    for sid in sorted(ambiguous):
        findings.append({"segment_id": sid, "kind": "ambiguous_source_id", "detail": "source_id repeats in inventory; assign unique span IDs before coverage can be decided"})

    uses = defaultdict(list)
    tracked_order = []
    for pos, seg in enumerate(data["segments"]):
        source_id = seg.get("source_id")
        if not isinstance(source_id, str) or not source_id:
            findings.append({"segment_id": seg.get("segment_id", "<missing>"), "kind": "untracked_source_segment", "detail": f"aligned segment {pos} needs a source_id when source_inventory is supplied"})
            continue
        uses[source_id].append(seg)
        tracked_order.append(source_id)
    for sid, items in by_id.items():
        if sid in ambiguous:
            continue
        item = items[0]
        matched = uses.get(sid, [])
        if not matched:
            findings.append({"segment_id": sid, "kind": "missing_source_segment", "detail": f"inventory {item.get('kind', 'segment')} is not aligned"})
            continue
        if len(matched) > 1:
            findings.append({"segment_id": sid, "kind": "duplicate_source_segment", "detail": "source_id is aligned more than once"})
            continue
        seg = matched[0]
        if seg.get("source") != item["source"]:
            findings.append({"segment_id": sid, "kind": "source_span_mismatch", "detail": "aligned source is not the inventory's exact span"})
        definition = item.get("locked_definition")
        if definition is not None:
            keys = ("source_expansion", "source_acronym", "target_expansion", "target_acronym")
            if not isinstance(definition, dict) or any(not isinstance(definition.get(k), str) or not definition[k] for k in keys):
                findings.append({"segment_id": sid, "kind": "invalid_locked_definition", "detail": "locked_definition requires four supplied literal terms"})
            elif not all(definition[k] in seg["source"] for k in keys[:2]) or not all(definition[k] in seg["target"] for k in keys[2:]):
                findings.append({"segment_id": sid, "kind": "missing_locked_definition", "detail": "a supplied bilingual definition literal is absent; meaning still requires human review"})
    for sid in sorted(set(uses) - set(by_id)):
        findings.append({"segment_id": sid, "kind": "unknown_source_id", "detail": "aligned source_id is absent from inventory"})
    inventory_order = {item["source_id"]: pos for pos, item in enumerate(inventory)
                       if isinstance(item, dict) and isinstance(item.get("source_id"), str)
                       and item["source_id"] not in ambiguous}
    aligned_positions = [inventory_order[sid] for sid in tracked_order
                         if sid in inventory_order and len(uses[sid]) == 1]
    if aligned_positions != sorted(aligned_positions):
        findings.append({"segment_id": "<inventory>", "kind": "source_order_mismatch", "detail": "one-to-one aligned segments are not in source_inventory order; explicit reordering or spanning requires human review"})
    return findings


def main(argv):
    if len(argv) != 3 or argv[1] != "check":
        print("usage: check_anchors.py check FILE.json", file=sys.stderr)
        return 2
    try:
        data = json.loads(Path(argv[2]).read_text(encoding="utf-8"))
        if not isinstance(data.get("segments"), list):
            raise ValueError("top-level 'segments' must be a list")
        findings = [f for seg in data["segments"] for f in check_segment(seg)] + check_coverage(data)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError, AttributeError) as exc:
        print(json.dumps({"status": "invalid", "error": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps({"status": "pass" if not findings else "warning", "segments_checked": len(data["segments"]), "inventory_checked": len(data.get("source_inventory", [])), "findings": findings}, ensure_ascii=False, indent=2))
    return 0 if not findings else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
