"""Compare a real two-stage root pipeline to the original serial native loop."""
import json
from pathlib import Path
import shutil
from statistics import median
import subprocess
import sys
from unittest.mock import patch
import os

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_deferred_histories import probe
from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).resolve().parent
OUT = ROOT/"results/local-v6-ordered-root-workers-2026-11-21-v2"
PROFILE = ROOT/"results/local-v6-root-pipeline-profile-2026-11-21-v1"


def build(dest):
    src = dest/"sources"
    shutil.copytree(probe.BASE, src)
    h = src/"search.hpp"
    code = h.read_text()
    code = "#include <condition_variable>\n#include <future>\n#include <deque>\n"+code
    code = replace(code, "    bool threat_search=false;", """    const bool ordered_enabled=std::getenv("FOW_ORDERED_ROOT_WORKER")!=nullptr;
    size_t ordered_roots=0;
    bool threat_search=false;""")
    a = code.index("            list=actions(node->board);")
    b = code.index("            auto values=evaluator.children", a)
    c = code.index("            for(size_t i=0;i<children.size();i++)if(!children[i]->terminal)", b)
    d = code.index("expansions++;return true;", c)
    declare = """auto& node=w.node; auto& list=w.list; auto& children=w.children;
        auto& threat_scores=w.threat_scores;"""
    prepare = "void prepare_root(PreparedRoot& w) {\n"+declare+" auto& boards=w.boards;\n"+code[a:b]+"\n}\n"
    publish = "void publish_root(PreparedRoot& w,Vec values) {\n"+declare+"\n"+code[c:d]+"expansions++;\n}\n"
    insert = (HERE/"ordered_roots.inc").read_text()+"\n"+prepare+publish
    insert = replace(insert, "        prepare_root(*work);", "        prepare_root(*work);\n        ++ordered_roots;")
    cutoff = "    WeightedRoots weighted_roots(bool gadget) const {"
    code = replace(code, cutoff, insert+"\n"+cutoff)
    hook = '        phase="root-evaluation";\n        for(auto& r:roots)expand(r.node,*evaluators[0]);'
    code = replace(code, hook, """        phase="root-evaluation";
        ordered_roots=0;
        if(ordered_enabled) expand_ordered_roots();
        else for(auto& r:roots)expand(r.node,*evaluators[0]);""")
    code = replace(code, '        m.fields["strategy"]=strategy.json();return',
                   '        m.flag("orderedEnabled",ordered_enabled);m.set("pipelinedRoots",ordered_roots);\n        m.fields["strategy"]=strategy.json();return')
    h.write_text(code)
    exe = dest/"brain"
    subprocess.run(["c++","-std=c++17","-O3","-pthread",src/"brain.cpp","-o",exe],check=True)
    return exe


def run():
    report = json.loads((PROFILE/"summary.json").read_bytes())
    assert report["qualifiesForImplementation"]
    OUT.mkdir(exist_ok=False)
    binary = build(OUT)
    contract = OUT/"root_worker_check"
    subprocess.run(["c++","-std=c++17","-O2","-pthread","-I",OUT/"sources",HERE/"root_worker_check.cpp","-o",contract],check=True)
    proc = subprocess.run([contract,probe.ENGINE],check=True,timeout=30,text=True,capture_output=True)
    probe.save(OUT/"qualification.json",json.loads(proc.stdout))
    roster = json.loads((probe.LOCAL/"roster.json").read_bytes())
    sources = [*probe.BASE.iterdir(),HERE/"root_pipeline_playing.md",HERE/"ordered_roots.inc",
               HERE/"ordered_roots.py",HERE/"root_worker_check.cpp",OUT/"sources/search.hpp",binary,contract,
               HERE/"ordered_arm_contract.md",probe.ENGINE,probe.LOCAL/"roster.json",PROFILE/"summary.json"]
    probe.save(OUT/"pins.json",{str(p.relative_to(ROOT)):probe.sha(p) for p in sources if p.is_file()})
    cases = []
    for i,spec in enumerate(roster):
        name = spec["id"]+"-"+spec["color"]
        folder = OUT/name
        folder.mkdir()
        archived = json.loads((probe.LOCAL/name/("run-0.json" if i%2==0 else "run-1.json")).read_bytes())
        expected = [probe.semantics(r) for r in archived]
        elapsed = {True:[], False:[]}
        worker_type = probe.Worker
        for rep,enabled in enumerate((False,True,True,False) if i%2==0 else (True,False,False,True)):
            def start_worker(*args):
                # The shared replay driver has already cleared all feature flags here.
                with patch.dict(os.environ, {"FOW_ORDERED_ROOT_WORKER":"1"} if enabled else {}):
                    return worker_type(*args)
            with patch.object(probe,"Worker",start_worker):
                rows = probe.trial(binary,spec,False,False,12)
            probe.save(folder/f"run-{rep}.json",rows)
            if not all(r["orderedEnabled"] is enabled for r in rows) or bool(sum(r["pipelinedRoots"] for r in rows)) != enabled:
                raise RuntimeError(f"Missing native arm receipt {name} {rep}")
            if [probe.semantics(r) for r in rows]!=expected:
                raise RuntimeError(f"Fixed-work disagreement in {name} {rep}")
            elapsed[enabled].append(sum(r["searchSeconds"] for r in rows))
        base, new = median(elapsed[False]), median(elapsed[True])
        cases.append(dict(id=name,color=spec["color"],serialSeconds=base,pipelineSeconds=new,
                          reduction=1-new/base))
    reduction = median(r["reduction"] for r in cases)
    colors = {side:median(r["reduction"] for r in cases if r["color"]==side) for side in ("white","black")}
    result = dict(cases=cases,medianReduction=reduction,byColor=colors,fixedWorkDecisions=12*len(cases),
                  fullGames=0,qualifies=reduction>=.08 and min(colors.values())>0)
    probe.save(OUT/"summary.json",result)
    print(json.dumps({k:v for k,v in result.items() if k!="cases"}))


if __name__ == "__main__":
    with compute_slot("Ordered two-core root construction with original V6 engine sequence"):
        run()
