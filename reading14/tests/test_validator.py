#!/usr/bin/env python3
import hashlib, importlib.util, json, subprocess, sys, tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]; VALIDATOR=ROOT/"validator.py"
spec=importlib.util.spec_from_file_location("validator",VALIDATOR); v=importlib.util.module_from_spec(spec); spec.loader.exec_module(v)

def run(args,cwd): return subprocess.run([sys.executable,str(VALIDATOR),*args],cwd=cwd,text=True,capture_output=True)
def write(p,obj): p.write_text(json.dumps(obj,ensure_ascii=False),encoding="utf-8")
def source_id(p): return "source:sha256:"+hashlib.sha256(p.read_bytes()).hexdigest()

def record(sid,file,para,quote,subject="A",obj="1",direction="supports",kind="observation",links=None,scope=None):
    r={"synthetic":True,"assertion":{"subject":subject,"relation":"reports","object":obj,"scope":scope or ["test"],"kind":kind},
       "evidence":[{"source_id":sid,"quote":quote,"locator":{"file":file,"paragraph":para},"support_direction":direction}],
       "source":{"title":"Synthetic","authors":[],"year":None,"version":"1","identifiers":{}},
       "nanopub_publication":{"created_at":"2026-01-01T00:00:00Z","created_by":"test","version":"1"},
       "uncertainty":{"level":"low","reasons":["synthetic test"]}}
    if links is not None: r["conflict"]={"linked_observations":links}
    r["id"]=v.stable_id(r); return r

def main():
  tests=[]
  with tempfile.TemporaryDirectory() as td:
    p=Path(td); (p/"a.txt").write_text("first quote\n\nsecond quote\n",encoding="utf-8"); sid=source_id(p/"a.txt")
    good=record(sid,"a.txt",1,"first quote"); nano={"nanopublications":[good]}; write(p/"n.json",nano)
    tests.append(("source quote resolves",run(["--nano","n.json","--source-root","."],p).returncode==0))
    drift=record(sid,"a.txt",1,"first  quote"); write(p/"n.json",{"nanopublications":[drift]})
    tests.append(("actual quote drift",run(["--nano","n.json","--source-root","."],p).returncode!=0))
    neighbor=record(sid,"a.txt",1,"second quote"); write(p/"n.json",{"nanopublications":[neighbor]})
    rr=run(["--nano","n.json","--source-root","."],p)
    tests.append(("neighbor segment caught",rr.returncode!=0 and "neighboring segment" in rr.stdout))
    badhash=record("source:sha256:"+"0"*64,"a.txt",1,"first quote"); write(p/"n.json",{"nanopublications":[badhash]})
    tests.append(("declared hash checked",run(["--nano","n.json","--source-root","."],p).returncode!=0))
    write(p/"n.json",{"nanopublications":[good,good]})
    tests.append(("duplicate IDs",run(["--nano","n.json","--source-root","."],p).returncode!=0))
    changed=json.loads(json.dumps(good)); changed["assertion"]["object"]="2"
    tests.append(("stable ID detects change",v.stable_id(changed)!=good["id"]))
    collision_a=json.loads(json.dumps(good)); collision_b=json.loads(json.dumps(good))
    collision_a["assertion"]["scope"]=["x;y"]; collision_b["assertion"]["scope"]=["x","y"]
    tests.append(("canonical tuple avoids delimiter collision",v.stable_id(collision_a)!=v.stable_id(collision_b)))
    # Two opposing primary observations and an explicit cross-source conflict.
    (p/"b.txt").write_text("A reports 2.\n",encoding="utf-8"); sid2=source_id(p/"b.txt")
    opp=record(sid2,"b.txt",1,"A reports 2.",obj="2",direction="contradicts")
    con=record(sid,"a.txt",1,"first quote",subject="A result",obj="conflicted",direction="mixed",kind="cross_source_conflict",links=[good["id"],opp["id"]])
    con["evidence"].append({"source_id":sid2,"quote":"A reports 2.","locator":{"file":"b.txt","line":1},"support_direction":"contradicts"}); con["id"]=v.stable_id(con)
    conflict_doc={"nanopublications":[good,opp,con]}; write(p/"n.json",conflict_doc)
    tests.append(("two opposing references linked",run(["--nano","n.json","--source-root",".","--trig-out","out.trig"],p).returncode==0))
    trig1=(p/"out.trig").read_bytes(); run(["--nano","n.json","--source-root",".","--trig-out","out2.trig"],p)
    tests.append(("stable serialization",trig1==(p/"out2.trig").read_bytes() and trig1.count(b"np:hasAssertion")==3))
    # Same relationship under different conditions and epistemic roles must not
    # collapse into one unconditional RDF fact.
    scoped_a=record(sid,"a.txt",1,"first quote",scope=["condition alpha"])
    scoped_b=record(sid2,"b.txt",1,"A reports 2.",direction="contradicts",scope=["condition beta"])
    interpreted=record(sid,"a.txt",1,"first quote",kind="author_interpretation",scope=["model explanation"])
    scoped_conflict=record(sid,"a.txt",1,"first quote",subject="A result",obj="conflicted",direction="mixed",kind="cross_source_conflict",links=[scoped_a["id"],scoped_b["id"]],scope=["cross-condition comparison"])
    scoped_conflict["evidence"].append({"source_id":sid2,"quote":"A reports 2.","locator":{"file":"b.txt","line":1},"support_direction":"contradicts"}); scoped_conflict["id"]=v.stable_id(scoped_conflict)
    write(p/"n.json",{"nanopublications":[scoped_a,scoped_b,interpreted,scoped_conflict]})
    sr=run(["--nano","n.json","--source-root",".","--trig-out","scoped.trig"],p); st=(p/"scoped.trig").read_text(encoding="utf-8")
    tests.append(("scopes and epistemic roles survive TriG",sr.returncode==0 and all(x in st for x in ('rdf:value "condition alpha"','rdf:value "condition beta"','han:assertionKind "author_interpretation"','han:supportDirection "contradicts"'))))
    tests.append(("conflict links independently queryable",st.count("han:conflictsWith")==2 and "han:mainStatement" in st))
    bare=f"<{v.iri('entity:A')}> <{v.iri('relation:reports')}> "
    tests.append(("no unconditional science triple",st.count(" a rdf:Statement ;")==4 and "rdf:subject" in st and "rdf:predicate" in st and "rdf:object" in st and bare not in st))
    try:
      import rdflib
      g=rdflib.Dataset(); g.parse(p/"out.trig",format="trig"); tests.append(("optional RDF parser",len(g)>0))
    except ImportError: print("SKIP optional RDF parser (rdflib not installed)")
    badcon=json.loads(json.dumps(con)); badcon["conflict"]["linked_observations"]=[good["id"]]; badcon["id"]=v.stable_id(badcon); write(p/"n.json",{"nanopublications":[good,opp,badcon]})
    tests.append(("conflict needs two links",run(["--nano","n.json","--source-root","."],p).returncode!=0))
    write(p/"n.json",{"nanopublications":[]}); empty=run(["--nano","n.json"],p)
    tests.append(("empty corpus honest",empty.returncode==0 and "proves no extraction coverage" in empty.stdout))
    schema={"type":"object","required":["case_id","count","flag","nested"],"additionalProperties":False,"properties":{"case_id":{"type":"string"},"count":{"type":"integer"},"flag":{"type":"boolean"},"nested":{"type":"object","required":["x"],"properties":{"x":{"type":"array","items":{"type":"string"}}}}}}
    case={"case_id":"c","output_contract":schema}; write(p/"case.json",case)
    write(p/"result.json",{"case_id":"c","count":True,"flag":1,"nested":{"x":[3]}})
    tests.append(("bool integer and nested types",run(["--case","case.json","--result","result.json"],p).returncode!=0))
    unknown=json.loads(json.dumps(schema)); unknown["properties"]["count"]["minimum"]=2; write(p/"case.json",{"case_id":"c","output_contract":unknown}); write(p/"result.json",{"case_id":"c","count":1,"flag":True,"nested":{"x":[]}})
    ru=run(["--case","case.json","--result","result.json"],p)
    tests.append(("unknown schema constraint disclosed",ru.returncode==0 and "not enforced" in ru.stdout))
  for name,ok in tests: print(("PASS " if ok else "FAIL ")+name)
  failed=[n for n,o in tests if not o]
  if failed: raise SystemExit("failed: "+", ".join(failed))
  print(f"{len(tests)} tests passed; fixture count=20 assertions")

if __name__=="__main__": main()
