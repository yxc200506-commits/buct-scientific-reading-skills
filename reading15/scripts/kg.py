#!/usr/bin/env python3
"""Deterministic validator, query engine, and JSONL round-trip for evidence KGs."""
import argparse, hashlib, json, sys
from pathlib import Path

def load(path):
    with open(path, encoding="utf-8") as f: return json.load(f)

def dump(obj, path=None):
    text = json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if path: Path(path).write_text(text, encoding="utf-8")
    else: print(text, end="")

def stable_id(kind, *parts):
    raw = "\x1f".join(str(x).strip() for x in parts)
    return kind + "-" + hashlib.sha256(raw.encode()).hexdigest()[:12]

def validate(doc_path, graph_path):
    docs, graph = load(doc_path), load(graph_path); errors=[]; warnings=[]
    paras={}
    doc_sources=set()
    for s in docs.get("sources", []):
        sid=s.get("source_id")
        if not sid or sid in doc_sources:
            errors.append("missing or duplicate documents source_id: "+str(sid))
        doc_sources.add(sid)
        for p in s.get("paragraphs", []):
            key=(sid,p.get("paragraph_id"))
            if not p.get("paragraph_id") or key in paras:
                errors.append("missing or duplicate paragraph identity: "+str(key))
                continue
            paras[key]=p.get("text","")
    sources=set()
    for s in graph.get("sources",[]):
        sid=s.get("source_id")
        if not sid or sid in sources: errors.append("missing or duplicate graph source_id: "+str(sid))
        sources.add(sid)
    nodes={n.get("id"):n for n in graph.get("nodes",[])}
    if graph.get("schema_version") != "kg-1.0": errors.append("schema_version must be kg-1.0")
    for group in ("sources","nodes","edges"):
        if not isinstance(graph.get(group),list): errors.append(group+" must be a list")
    def evidence(owner, items):
        if not items: errors.append(owner+": missing evidence"); return
        for i,e in enumerate(items):
            key=(e.get("source_id"),e.get("paragraph_id")); q=e.get("quote","")
            if key not in paras: errors.append(f"{owner}.evidence[{i}]: unknown source/paragraph {key}")
            elif not q or q not in paras[key]: errors.append(f"{owner}.evidence[{i}]: quote not found verbatim")
            if e.get("source_id") not in sources: errors.append(f"{owner}.evidence[{i}]: source absent from graph")
    seen=set()
    for n in graph.get("nodes",[]):
        nid=n.get("id")
        if not nid or nid in seen: errors.append("missing or duplicate node id: "+str(nid))
        seen.add(nid); evidence("node "+str(nid),n.get("evidence"))
    seen=set()
    for e in graph.get("edges",[]):
        eid=e.get("id")
        if not eid or eid in seen: errors.append("missing or duplicate edge id: "+str(eid))
        seen.add(eid)
        if e.get("source") not in nodes or e.get("target") not in nodes: errors.append(str(eid)+": dangling endpoint")
        if e.get("direction") != "source_to_target": errors.append(str(eid)+": direction must be source_to_target")
        if not isinstance(e.get("conditions"),dict): errors.append(str(eid)+": conditions must be object")
        if not e.get("assertion_scope"): errors.append(str(eid)+": missing assertion_scope")
        evidence("edge "+str(eid),e.get("evidence"))
    for a in graph.get("alignment_decisions",[]):
        if a.get("decision") not in {"merge","keep_separate","pending"}: errors.append(str(a.get("id"))+": invalid alignment decision")
        for x in a.get("candidates",[]):
            if x not in nodes: errors.append(str(a.get("id"))+": unknown alignment candidate "+str(x))
        evidence("alignment "+str(a.get("id")),a.get("evidence"))
    if not graph.get("open_items"): warnings.append("no open_items recorded; verify that absence is genuine")
    return {"status":"valid" if not errors else "invalid","errors":errors,"warnings":warnings,
            "counts":{"sources":len(sources),"nodes":len(nodes),"edges":len(graph.get("edges",[])),"paragraphs":len(paras)}}

def query(graph, args):
    nodes={n["id"]:n for n in graph.get("nodes",[])}
    def ev_source(obj): return any(x.get("source_id")==args.source_id for x in obj.get("evidence",[])) if args.source_id else True
    def entity_match(n):
        if not args.entity: return True
        z=args.entity.casefold()
        return z in n.get("label","").casefold() or any(z in m.get("text","").casefold() for m in n.get("mentions",[]))
    def exact_entity_match(n, text):
        z=text.casefold()
        values=[n.get("label","")]
        values.extend(m.get("text","") for m in n.get("mentions",[]))
        values.extend(a.get("text","") if isinstance(a,dict) else str(a) for a in n.get("aliases",[]))
        return any(z == value.casefold() for value in values)
    def resolve(text, node_id, role):
        if node_id:
            if node_id not in nodes: return None, {"role":role,"selector":node_id,"reason":"unknown node id","candidates":[]}
            return {node_id}, None
        if not text: return None, None
        ids={nid for nid,n in nodes.items() if exact_entity_match(n,text) and ev_source(n)}
        candidates=[{"id":nid,"label":nodes[nid].get("label"),"type":nodes[nid].get("type")} for nid in sorted(ids)]
        if not ids: return None, {"role":role,"selector":text,"reason":"no exact label, mention, or alias matched","candidates":[]}
        if len(ids)>1: return None, {"role":role,"selector":text,"reason":"ambiguous entity; select a stable node id","candidates":candidates}
        return ids, None
    from_ids, from_problem=resolve(args.from_entity,args.from_id,"from")
    to_ids, to_problem=resolve(args.to_entity,args.to_id,"to")
    problems=[x for x in (from_problem,to_problem) if x]
    matched_nodes=[]
    if args.entity:
        for n in nodes.values():
            if entity_match(n) and ev_source(n):
                matched_nodes.append(n if args.show_evidence else {k:v for k,v in n.items() if k!="evidence"})
    selected=[]
    if problems:
        return {"status":"ambiguous" if any(p["reason"].startswith("ambiguous") for p in problems) else "no_match",
                "question":args.question,"filters":{"entity":args.entity,"relation":args.relation,"source_id":args.source_id,
                "conditions":args.condition,"from_entity":args.from_entity,"from_id":args.from_id,
                "to_entity":args.to_entity,"to_id":args.to_id,"include_reverse":args.include_reverse},
                "resolution_problems":problems,"node_count":len(matched_nodes),"matched_nodes":matched_nodes,
                "result_count":0,"results":[],"interpretation":"endpoint selector was not uniquely resolved; no edges were returned"}
    for e in graph.get("edges",[]):
        if args.relation and e.get("relation") != args.relation: continue
        if not ev_source(e): continue
        if args.entity and not (entity_match(nodes.get(e.get("source"),{})) or entity_match(nodes.get(e.get("target"),{}))): continue
        orientation="forward"
        direct_from=from_ids is None or e.get("source") in from_ids
        direct_to=to_ids is None or e.get("target") in to_ids
        if not (direct_from and direct_to):
            reverse_from=from_ids is None or e.get("target") in from_ids
            reverse_to=to_ids is None or e.get("source") in to_ids
            if not args.include_reverse or not (reverse_from and reverse_to): continue
            orientation="reverse"
        ok=True
        for item in args.condition:
            if "=" not in item: raise ValueError("condition must be KEY=VALUE")
            k,v=item.split("=",1)
            if str(e.get("conditions",{}).get(k)) != v: ok=False
        if ok:
            row={"edge":e,"source_node":nodes.get(e.get("source")),"target_node":nodes.get(e.get("target"))}
            row["match_orientation"]=orientation
            if not args.show_evidence:
                row["edge"]={k:v for k,v in e.items() if k!="evidence"}
            selected.append(row)
    if selected: meaning="supported graph edges matched; scope is limited to supplied evidence"
    elif matched_nodes or from_ids or to_ids: meaning="entities matched, but no supported graph edge matched the filters"
    else: meaning="no supported graph entity or edge matched"
    return {"status":"ok","question":args.question,"filters":{"entity":args.entity,"relation":args.relation,"source_id":args.source_id,"conditions":args.condition,
            "from_entity":args.from_entity,"from_id":args.from_id,"to_entity":args.to_entity,"to_id":args.to_id,"include_reverse":args.include_reverse},
            "node_count":len(matched_nodes),"matched_nodes":matched_nodes,"result_count":len(selected),"results":selected,"interpretation":meaning}

KINDS=("sources","nodes","edges","alignment_decisions","open_items","change_records")
def export_jsonl(src,dst):
    g=load(src)
    with open(dst,"w",encoding="utf-8") as f:
        f.write(json.dumps({"kind":"meta","schema_version":g.get("schema_version")},ensure_ascii=False)+"\n")
        for plural in KINDS:
            for value in g.get(plural,[]): f.write(json.dumps({"kind":plural[:-1] if plural.endswith("s") else plural,"value":value},ensure_ascii=False)+"\n")
    return {"status":"exported","path":str(dst)}

def import_jsonl(src,dst):
    g={"schema_version":"kg-1.0",**{k:[] for k in KINDS}}
    reverse={k[:-1] if k.endswith("s") else k:k for k in KINDS}
    with open(src,encoding="utf-8") as f:
        for line in f:
            row=json.loads(line); kind=row.get("kind")
            if kind=="meta": g["schema_version"]=row.get("schema_version"); continue
            if kind not in reverse: raise ValueError("unknown JSONL kind: "+str(kind))
            g[reverse[kind]].append(row["value"])
    dump(g,dst); return {"status":"imported","path":str(dst)}

def main():
    p=argparse.ArgumentParser(); sub=p.add_subparsers(dest="cmd",required=True)
    v=sub.add_parser("validate"); v.add_argument("documents"); v.add_argument("graph")
    q=sub.add_parser("query"); q.add_argument("graph"); q.add_argument("--question",required=True); q.add_argument("--entity"); q.add_argument("--relation"); q.add_argument("--source-id"); q.add_argument("--condition",action="append",default=[]); q.add_argument("--show-evidence",action="store_true")
    q.add_argument("--from-entity",help="exact source-node label, mention, or alias"); q.add_argument("--from-id",help="stable source-node id")
    q.add_argument("--to-entity",help="exact target-node label, mention, or alias"); q.add_argument("--to-id",help="stable target-node id")
    q.add_argument("--include-reverse",action="store_true",help="also match the endpoint selectors with source and target swapped")
    e=sub.add_parser("export"); e.add_argument("graph"); e.add_argument("jsonl")
    i=sub.add_parser("import"); i.add_argument("jsonl"); i.add_argument("graph")
    s=sub.add_parser("id"); s.add_argument("kind"); s.add_argument("parts",nargs="+")
    a=p.parse_args()
    try:
        if a.cmd=="query" and ((a.from_entity and a.from_id) or (a.to_entity and a.to_id)):
            raise ValueError("use either entity text or node id for each endpoint, not both")
        if a.cmd=="validate": out=validate(a.documents,a.graph)
        elif a.cmd=="query": out=query(load(a.graph),a)
        elif a.cmd=="export": out=export_jsonl(a.graph,a.jsonl)
        elif a.cmd=="import": out=import_jsonl(a.jsonl,a.graph)
        else: out={"id":stable_id(a.kind,*a.parts)}
        dump(out); sys.exit(2 if out.get("status")=="invalid" else 0)
    except (OSError,ValueError,json.JSONDecodeError) as ex:
        dump({"status":"error","error":str(ex)}); sys.exit(2)
if __name__=="__main__": main()
