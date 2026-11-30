#!/usr/bin/env python3
"""Deterministic, lightweight checks for aligned scientific segments."""

import json
import re
import sys
from pathlib import Path

QTY = re.compile(r"(?<![\w.])(?:[<>≤≥~≈]\s*)?[-+]?\d+(?:\.\d+)?(?:\s*[–-]\s*\d+(?:\.\d+)?)?(?:\s*±\s*\d+(?:\.\d+)?)?\s*(?:%|nm|μm|um|mm|cm|mW|W|kW|mA|A|mV|V|K|°C|Pa|kPa|MPa|GPa|Hz|kHz|MHz|GHz|s|ms|μs|us|min|h|mol|mmol|μmol|umol|g|mg|μg|ug|kg|mL|ml|L)(?=$|[\s,.;:，。；：)\]）])", re.I)
REF = re.compile(r"\[(?:\d+(?:\s*[-,]\s*\d+)*)\]|\b(?:Eq\.|Equation|Fig\.|Figure|Table)\s*\d+[A-Za-z]?", re.I)
PLACEHOLDER = re.compile(r"<(?:(?:EQ|REF|CITE|FIG|TABLE)[_:.-][^<>]+)>|\{\{(?:(?:eq|ref|cite|fig|table)):[^{}]+\}\}", re.I)
NEG_EN = re.compile(r"\b(?:not|no|neither|without|failed\s+to)\b", re.I)
NEG_ZH = re.compile(r"(?:未|不|无|并非|没有)")
HEDGE_EN = re.compile(r"\b(?:may|might|could|suggests?|approximately|about|likely|possibly)\b", re.I)
HEDGE_ZH = re.compile(r"(?:可能|或许|提示|表明|约|大概|似乎)")


def norm_quantity(value):
    return re.sub(r"\s+", "", value).replace("um", "μm").replace("ug", "μg").replace("us", "μs").lower()


def quantities(text):
    return [norm_quantity(m.group(0)) for m in QTY.finditer(text)]


def local_quantities(text, anchor):
    """Quantities in the anchor's clause; anchors must be explicit and unique."""
    positions = [m.start() for m in re.finditer(re.escape(anchor), text, re.I)]
    if len(positions) != 1:
        return None
    clauses = re.split(r"[.;；。]|\bwhereas\b|\bwhile\b|而|但", text, flags=re.I)
    for clause in clauses:
        if re.search(re.escape(anchor), clause, re.I):
            return quantities(clause)
    return []


def token_set(pattern, text):
    return [m.group(0).lower() for m in pattern.finditer(text)]


def check_segment(seg):
    sid = seg.get("segment_id", "<missing>")
    src, tgt = seg.get("source", ""), seg.get("target", "")
    findings = []
    if not sid or not isinstance(src, str) or not isinstance(tgt, str) or not src or not tgt:
        return [{"segment_id": sid, "kind": "invalid_segment", "detail": "segment_id, source, and target must be non-empty strings"}]
    if sorted(quantities(src)) != sorted(quantities(tgt)):
        findings.append({"segment_id": sid, "kind": "quantity_inventory", "detail": "quantity-unit inventory differs"})
    if sorted(x.lower() for x in REF.findall(src)) != sorted(x.lower() for x in REF.findall(tgt)):
        findings.append({"segment_id": sid, "kind": "protected_reference", "detail": "equation/figure/table/citation token differs"})
    if sorted(x.lower() for x in PLACEHOLDER.findall(src)) != sorted(x.lower() for x in PLACEHOLDER.findall(tgt)):
        findings.append({"segment_id": sid, "kind": "protected_placeholder", "detail": "equation/reference placeholder differs"})
    source_lang = seg.get("source_lang", "en").lower()
    src_neg = bool((NEG_EN if source_lang == "en" else NEG_ZH).search(src))
    tgt_neg = bool((NEG_ZH if source_lang == "en" else NEG_EN).search(tgt))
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


def main(argv):
    if len(argv) != 3 or argv[1] != "check":
        print("usage: check_anchors.py check FILE.json", file=sys.stderr)
        return 2
    try:
        data = json.loads(Path(argv[2]).read_text(encoding="utf-8"))
        if not isinstance(data.get("segments"), list):
            raise ValueError("top-level 'segments' must be a list")
        findings = [f for seg in data["segments"] for f in check_segment(seg)]
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError, AttributeError) as exc:
        print(json.dumps({"status": "invalid", "error": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps({"status": "pass" if not findings else "warning", "segments_checked": len(data["segments"]), "findings": findings}, ensure_ascii=False, indent=2))
    return 0 if not findings else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
