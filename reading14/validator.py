#!/usr/bin/env python3
"""Offline contract, source-evidence, ID, and RDF TriG checks (stdlib only)."""
import argparse, hashlib, json, re, sys
from pathlib import Path

HEX64 = re.compile(r"^[0-9a-f]{64}$")
KINDS = {"observation", "author_interpretation", "cross_source_conflict"}
DIRECTIONS = {"supports", "contradicts", "mixed"}
LEVELS = {"low", "medium", "high"}
NP = "http://www.nanopub.org/nschema#"

def load(path):
    with Path(path).open("r", encoding="utf-8") as f: return json.load(f)

def canonical_tuple(record):
    """Unambiguous UTF-8 JSON array; never delimiter concatenation."""
    a = record["assertion"]
    ev = record["evidence"]
    value = [a["subject"], a["relation"], a["object"], a["scope"], a["kind"],
             [[x["source_id"], x["quote"], x["locator"], x["support_direction"]] for x in ev],
             (record.get("conflict") or {}).get("linked_observations", [])]
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))

def stable_id(record):
    return "nano:sha256:" + hashlib.sha256(canonical_tuple(record).encode("utf-8")).hexdigest()

def check_shape(value, spec, at, errors):
    """Conservative JSON-Schema subset, or exact exemplar shape.

    Unknown schema keywords are reported as warnings by the caller; this routine
    never pretends to implement them.
    """
    if isinstance(spec, dict) and any(k in spec for k in ("type","properties","required","enum","items","additionalProperties")):
        typ=spec.get("type"); types={typ} if isinstance(typ,str) else set(typ or [])
        ok={"object":isinstance(value,dict),"array":isinstance(value,list),"string":isinstance(value,str),
            "number":isinstance(value,(int,float)) and not isinstance(value,bool),
            "integer":isinstance(value,int) and not isinstance(value,bool),"boolean":isinstance(value,bool),"null":value is None}
        if types and not any(ok.get(t,False) for t in types): errors.append(f"{at}: type mismatch {sorted(types)}"); return
        if isinstance(value,dict):
            props=spec.get("properties",{})
            for k in spec.get("required",[]):
                if k not in value: errors.append(f"{at}: missing required field {k}")
            if spec.get("additionalProperties") is False:
                for k in value:
                    if k not in props: errors.append(f"{at}: additional field forbidden: {k}")
            for k,sub in props.items():
                if k in value: check_shape(value[k],sub,f"{at}.{k}",errors)
        if isinstance(value,list) and "items" in spec:
            if not isinstance(spec["items"],(dict,list)): errors.append(f"{at}: unsupported non-schema items declaration")
            else:
                for i,item in enumerate(value): check_shape(item,spec["items"],f"{at}[{i}]",errors)
        if "enum" in spec and value not in spec["enum"]: errors.append(f"{at}: value outside enum")
    elif isinstance(spec,dict):
        if not isinstance(value,dict): errors.append(f"{at}: expected object"); return
        if set(value)!=set(spec): errors.append(f"{at}: fields must exactly match exemplar contract")
        for k in set(value)&set(spec): check_shape(value[k],spec[k],f"{at}.{k}",errors)
    elif isinstance(spec,list):
        if not isinstance(value,list): errors.append(f"{at}: expected array")
        elif spec:
            for i,item in enumerate(value): check_shape(item,spec[0],f"{at}[{i}]",errors)
    elif spec is not None:
        # bool is a subclass of int in Python; JSON says they are distinct.
        expected=type(spec)
        if expected is int: good=isinstance(value,int) and not isinstance(value,bool)
        elif expected is float: good=isinstance(value,(int,float)) and not isinstance(value,bool)
        else: good=isinstance(value,expected)
        if not good: errors.append(f"{at}: type differs from exemplar contract")

def schema_unknowns(spec, at="$"):
    known={"type","properties","required","enum","items","additionalProperties","description","title","default","$schema"}
    out=[]
    if isinstance(spec,dict) and any(k in spec for k in ("type","properties","required","enum","items","additionalProperties")):
        for k in spec:
            if k not in known: out.append(f"contract {at}: unsupported keyword '{k}' not enforced")
        for k,v in spec.get("properties",{}).items(): out += schema_unknowns(v,at+"."+k)
        if "items" in spec: out += schema_unknowns(spec["items"],at+"[]")
    return out

def nonempty(x): return isinstance(x,str) and bool(x.strip())

def safe_source(root, name):
    p=(root/name).resolve(); rr=root.resolve()
    if p != rr and rr not in p.parents: raise ValueError("source path escapes --source-root")
    return p

def segments(text, locator):
    """Return (claimed segment, neighbor segments, label). Indices are 1-based."""
    if "page" in locator:
        pages=text.split("\f"); n=locator["page"]
        if not isinstance(n,int) or isinstance(n,bool) or n<1 or n>len(pages): raise ValueError("page out of range")
        return pages[n-1], [x for i,x in enumerate(pages) if abs(i-(n-1))==1], f"page {n}"
    if "paragraph" in locator:
        paras=[x for x in re.split(r"(?:\r?\n)[ \t]*(?:\r?\n)+",text) if x.strip()]; n=locator["paragraph"]
        if not isinstance(n,int) or isinstance(n,bool) or n<1 or n>len(paras): raise ValueError("paragraph out of range")
        return paras[n-1], [x for i,x in enumerate(paras) if abs(i-(n-1))==1], f"paragraph {n}"
    if "line" in locator:
        lines=text.splitlines(); n=locator["line"]
        if not isinstance(n,int) or isinstance(n,bool) or n<1 or n>len(lines): raise ValueError("line out of range")
        return lines[n-1], [x for i,x in enumerate(lines) if abs(i-(n-1))==1], f"line {n}"
    raise ValueError("locator needs exactly one supported page, paragraph, or line")

def validate_nano(doc, source_root=None):
    errors,warnings=[],[]
    if not isinstance(doc,dict) or set(doc)!={"nanopublications"} or not isinstance(doc.get("nanopublications"),list):
        return ["nano: top level must contain only nanopublications array"],warnings
    rows=doc["nanopublications"]
    if not rows: warnings.append("nano: empty corpus is valid but proves no extraction coverage")
    ids={}; observations=set()
    for i,n in enumerate(rows):
        p=f"nano[{i}]"
        if not isinstance(n,dict): errors.append(p+": record must be object"); continue
        required={"id","synthetic","assertion","evidence","source","nanopub_publication","uncertainty"}
        allowed=required|{"conflict"}
        if not required<=set(n) or not set(n)<=allowed: errors.append(p+": record field set is invalid"); continue
        if not isinstance(n["synthetic"],bool): errors.append(p+".synthetic: must be boolean")
        a=n["assertion"]
        if not isinstance(a,dict) or set(a)!={"subject","relation","object","scope","kind"}: errors.append(p+".assertion: invalid fields"); continue
        if not all(nonempty(a.get(k)) for k in ("subject","relation","object")): errors.append(p+".assertion: subject/relation/object required")
        if not isinstance(a.get("scope"),list) or not all(nonempty(x) for x in a["scope"]): errors.append(p+".assertion.scope: must be string array")
        if a.get("kind") not in KINDS: errors.append(p+".assertion.kind: invalid enum")
        ev=n["evidence"]
        if not isinstance(ev,list) or not ev: errors.append(p+".evidence: non-empty array required"); ev=[]
        for j,e in enumerate(ev):
            q=f"{p}.evidence[{j}]"
            if not isinstance(e,dict) or set(e)!={"source_id","quote","locator","support_direction"}: errors.append(q+": invalid fields"); continue
            if not nonempty(e.get("source_id")) or not nonempty(e.get("quote")): errors.append(q+": source_id/quote required")
            if e.get("support_direction") not in DIRECTIONS: errors.append(q+": invalid support_direction")
            loc=e.get("locator")
            if not isinstance(loc,dict) or not nonempty(loc.get("file")): errors.append(q+".locator: file required"); continue
            keys=[x for x in ("page","paragraph","line") if x in loc]
            if len(keys)!=1: errors.append(q+".locator: exactly one of page/paragraph/line required")
            if source_root:
                try:
                    fp=safe_source(source_root,loc["file"])
                    data=fp.read_bytes(); text=data.decode("utf-8")
                    sid=e["source_id"]
                    if sid.startswith("source:sha256:"):
                        declared=sid.split(":",2)[2]
                        actual=hashlib.sha256(data).hexdigest()
                        if not HEX64.fullmatch(declared) or declared!=actual: errors.append(q+": declared source hash does not match file bytes")
                    claimed,neighbors,label=segments(text,loc)
                    if e["quote"] not in claimed:
                        if any(e["quote"] in x for x in neighbors): errors.append(q+f": quote occurs in neighboring segment, not claimed {label}")
                        elif e["quote"] in text: errors.append(q+f": quote exists elsewhere, not claimed {label}")
                        else: errors.append(q+": exact UTF-8 quote not found (quote drift)")
                except (OSError,UnicodeDecodeError,ValueError) as ex: errors.append(q+": source check failed: "+str(ex))
            else: warnings.append(q+": source not checked; pass --source-root")
        src=n["source"]
        if not isinstance(src,dict) or set(src)!={"title","authors","year","version","identifiers"}: errors.append(p+".source: invalid bibliographic metadata")
        elif not (nonempty(src["title"]) and isinstance(src["authors"],list) and all(nonempty(x) for x in src["authors"]) and
                  (src["year"] is None or (isinstance(src["year"],int) and not isinstance(src["year"],bool))) and nonempty(src["version"]) and isinstance(src["identifiers"],dict)):
            errors.append(p+".source: invalid bibliographic types")
        pub=n["nanopub_publication"]
        if not isinstance(pub,dict) or set(pub)!={"created_at","created_by","version"} or not all(nonempty(pub.get(x)) for x in ("created_at","created_by","version")):
            errors.append(p+".nanopub_publication: invalid creation metadata")
        u=n["uncertainty"]
        if not isinstance(u,dict) or set(u)!={"level","reasons"} or u.get("level") not in LEVELS or not isinstance(u.get("reasons"),list) or not u["reasons"] or not all(nonempty(x) for x in u["reasons"]): errors.append(p+".uncertainty: invalid")
        try:
            expected=stable_id(n)
            if n.get("id")!=expected: errors.append(p+": stable ID differs from canonical JSON tuple")
        except (KeyError,TypeError): pass
        rid=n.get("id")
        if rid in ids: errors.append(p+f": duplicate ID also used by nano[{ids[rid]}]")
        else: ids[rid]=i
        if a.get("kind")=="observation": observations.add(rid)
    for i,n in enumerate(rows):
        if not isinstance(n,dict) or not isinstance(n.get("assertion"),dict): continue
        isconf=n["assertion"].get("kind")=="cross_source_conflict"; c=n.get("conflict")
        if isconf:
            if not isinstance(c,dict) or set(c)!={"linked_observations"} or not isinstance(c["linked_observations"],list) or len(set(c["linked_observations"]))<2:
                errors.append(f"nano[{i}].conflict: needs >=2 distinct linked_observations")
            else:
                for rid in c["linked_observations"]:
                    if rid not in observations: errors.append(f"nano[{i}].conflict: link is not a primary observation: {rid}")
                source_ids={e.get("source_id") for e in n.get("evidence",[]) if isinstance(e,dict)}
                if len(source_ids)<2: errors.append(f"nano[{i}].conflict: needs evidence from >=2 distinct sources")
        elif c is not None: errors.append(f"nano[{i}].conflict: only conflict records may contain conflict links")
    return errors,warnings

def iri(s):
    if s.startswith("nano:sha256:"): return "urn:"+s
    if s.startswith("http://") or s.startswith("https://") or s.startswith("urn:"): return s
    return "urn:han:"+hashlib.sha256(s.encode()).hexdigest()

def lit(s): return json.dumps(str(s),ensure_ascii=False)

def trig(doc):
    """Losslessly project record semantics without asserting a bare science fact.

    The relationship is represented as rdf:Statement data.  In particular, an
    author interpretation is not emitted as an unconditional subject/predicate/
    object triple.  Scope and evidence stance remain attached to queryable
    resources inside the standard four nanopublication graphs.
    """
    out=["@prefix np: <http://www.nanopub.org/nschema#> .","@prefix prov: <http://www.w3.org/ns/prov#> .","@prefix dct: <http://purl.org/dc/terms/> .","@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .","@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .","@prefix han: <urn:han:vocab:> .",""]
    for n in doc["nanopublications"]:
        base=iri(n["id"]); h=base+"#head"; ag=base+"#assertion"; pg=base+"#provenance"; pi=base+"#pubinfo"
        out += [f"<{h}> {{",f"  <{base}> a np:Nanopublication ;",f"    np:hasAssertion <{ag}> ;",f"    np:hasProvenance <{pg}> ;",f"    np:hasPublicationInfo <{pi}> .","}",f"<{ag}> {{"]
        a=n["assertion"]
        subject=iri("entity:"+a["subject"]); predicate=iri("relation:"+a["relation"]); stmt=base+"#statement"
        out += [f"  <{ag}> a han:Assertion ; han:assertionKind {lit(a['kind'])} ; han:mainStatement <{stmt}> .",
                f"  <{stmt}> a rdf:Statement ; rdf:subject <{subject}> ; rdf:predicate <{predicate}> ; rdf:object {lit(a['object'])} .",
                f"  <{subject}> dct:title {lit(a['subject'])} .",f"  <{predicate}> dct:title {lit(a['relation'])} ."]
        for j,scope in enumerate(a["scope"]):
            sn=f"{base}#scope-{j+1}"
            out += [f"  <{ag}> han:hasScope <{sn}> .",f"  <{sn}> a han:Scope ; han:scopeIndex {j+1} ; rdf:value {lit(scope)} ."]
        uncertainty=n["uncertainty"]
        out.append(f"  <{ag}> han:uncertaintyLevel {lit(uncertainty['level'])} .")
        for j,reason in enumerate(uncertainty["reasons"]):
            un=f"{base}#uncertainty-reason-{j+1}"
            out += [f"  <{ag}> han:uncertaintyReason <{un}> .",f"  <{un}> han:reasonIndex {j+1} ; rdf:value {lit(reason)} ."]
        if a["kind"]=="cross_source_conflict":
            for rid in n["conflict"]["linked_observations"]:
                out.append(f"  <{ag}> han:conflictsWith <{iri(rid)}#assertion> .")
        out += ["}",f"<{pg}> {{"]
        for j,e in enumerate(n["evidence"]):
            ev=f"{base}#evidence-{j+1}"; source=iri("source-id:"+e["source_id"]); loc=e["locator"]
            out += [f"  <{ag}> prov:wasDerivedFrom <{ev}> .",
                    f"  <{ev}> a han:Evidence ; han:evidenceIndex {j+1} ; han:supportDirection {lit(e['support_direction'])} ; prov:hadPrimarySource <{source}> ; dct:description {lit(e['quote'])} ; han:sourceFile {lit(loc['file'])} .",
                    f"  <{source}> a prov:Entity ; dct:identifier {lit(e['source_id'])} ."]
            for key in ("page","paragraph","line"):
                if key in loc: out.append(f"  <{ev}> han:{key} {loc[key]} .")
        src=n["source"]; source=base+"#source"
        out += ["}",f"<{pi}> {{",f"  <{base}> dct:created {lit(n['nanopub_publication']['created_at'])} ; prov:wasAttributedTo {lit(n['nanopub_publication']['created_by'])} ; dct:hasVersion {lit(n['nanopub_publication']['version'])} ; han:synthetic {str(n['synthetic']).lower()} ; dct:source <{source}> .",
                f"  <{source}> a prov:Entity ; dct:title {lit(src['title'])} ; dct:hasVersion {lit(src['version'])} ."]
        if src["year"] is not None: out.append(f"  <{source}> dct:issued {src['year']} .")
        for j,author in enumerate(src["authors"]):
            node=f"{base}#author-{j+1}"; out += [f"  <{source}> dct:creator <{node}> .",f"  <{node}> han:authorIndex {j+1} ; dct:title {lit(author)} ."]
        for j,(key,value) in enumerate(src["identifiers"].items()):
            node=f"{base}#identifier-{j+1}"; encoded=json.dumps(value,ensure_ascii=False,separators=(',',':'))
            out += [f"  <{source}> dct:identifier <{node}> .",f"  <{node}> han:identifierKey {lit(key)} ; rdf:value {lit(encoded)} ."]
        out += ["}",""]
    return "\n".join(out)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--case"); ap.add_argument("--result"); ap.add_argument("--nano")
    ap.add_argument("--source-root",type=Path); ap.add_argument("--trig-out",type=Path)
    args=ap.parse_args(); errors=[]; warnings=[]
    if bool(args.case)!=bool(args.result): errors.append("--case and --result must be supplied together")
    try:
        if args.case:
            case,result=load(args.case),load(args.result)
            if not isinstance(case,dict) or "output_contract" not in case: raise ValueError("case.json missing output_contract")
            contract=case["output_contract"]; warnings += schema_unknowns(contract)
            if not isinstance(result,dict) or result.get("case_id")!=case.get("case_id"): errors.append("result.case_id must match input")
            target=dict(result) if isinstance(result,dict) else result
            if isinstance(target,dict) and isinstance(contract,dict) and "case_id" not in contract and not ("properties" in contract and "case_id" in contract.get("properties",{})): target.pop("case_id",None)
            check_shape(target,contract,"result",errors)
        if args.nano:
            doc=load(args.nano); e,w=validate_nano(doc,args.source_root); errors+=e; warnings+=w
            if args.trig_out and not errors: args.trig_out.write_text(trig(doc),encoding="utf-8")
        elif args.source_root or args.trig_out: errors.append("--source-root/--trig-out require --nano")
        if not args.case and not args.nano: errors.append("supply --case/--result and/or --nano")
    except (OSError,json.JSONDecodeError,ValueError) as e: errors.append(str(e))
    for x in warnings: print("WARNING:",x)
    for x in errors: print("ERROR:",x)
    print(f"validation: {len(errors)} error(s), {len(warnings)} warning(s)")
    return 1 if errors else 0

if __name__=="__main__": sys.exit(main())
