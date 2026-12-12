"""Second mechanism check: keep references through the next opponent reveal."""
import json
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v7_deferred_reveal import study as base
from benchmarks.v7_belief_tail import engine_study as engine
from benchmarks.compute_slot import compute_slot

JOB="sketch5-v7-deferred-family-reveal-2026-11-24-v1"
PLAN=ROOT/"benchmarks/plans"/(JOB+".json")


def register():
    p=json.loads(base.PLAN.read_bytes())
    p["id"]=JOB
    for f in (base.PLAN,Path(__file__),base.HERE/"family.hpp"):
        p["hashes"][str(f.relative_to(ROOT))]=engine.digest(f)
    p["design"]="Follow-up on the same 17 development windows. Extend compact family references through the next opponent reveal. At the own observation, rule out hidden moves whose footprint cannot explain the private evidence even combined with our known move. At the enemy reveal skip successors that cannot repair visible square mismatches. Both arms use that same reveal kernel on top of the fast updater. Compare eager vs deferred within this run. Also report ordinary fast vs eager+sieve as a descriptive cross-run comparison. All absolute speeds include intermediate work and both search constructions. No qualification for strength off these reused cases."
    p["integrity"]+=" In audit mode independently check the final fast eager reference without the new sieve and compare all four ordered pools. Compare root receipts against the archived original fast reference. Reuse the original clock settings and fixed-work tree."
    if PLAN.exists() and json.loads(PLAN.read_bytes())!=p:raise ValueError("protocol locked")
    engine.save(PLAN,p)


def build_family(out):
    base.build(out)
    shutil.copy(base.HERE/"family.hpp",out/"family.hpp")
    f=out/"probe.cpp"
    s=f.read_text()
    replace=engine.replace_once
    s=replace(s,'#include "deferred.hpp"','#include "deferred.hpp"\n#include "family.hpp"')
    s=replace(s,'after{pool.states,{},{}};','after{pool.states,{},{}}, kept{pool.states,{},{}};')
    s=replace(s,'resolveOwnView(after,events[q+2],pool);','keepFamilies(after,events[q+2],side,kept);')
    s=replace(s,'step(*ref,events[q+2]);verify(pool.states,*ref);','step(*ref,events[q+2]);verify(kept,*ref);')
    s=replace(s,'t=now();step(pool,events[q+3]);double reveal=now()-t;',
              't=now();\n    if(lazy){nextReveal(kept,events[q+3],pool);std::vector<ChildRef>().swap(kept.ordered);}\n'
              '    else nextReveal(pool.states,events[q+3],pool);\n    double reveal=now()-t;')
    f.write_text(s)
    subprocess.run(["c++","-O3","-std=c++17","-pthread",str(f),"-o",str(out/"reveal-probe")],check=True)


def run():
    p=json.loads(PLAN.read_bytes())
    with compute_slot(JOB):
        for k,h in (p["hashes"]|p["remoteHashes"]).items():
            if engine.digest(ROOT/k)!=h:raise ValueError("pin "+k)
        prev=ROOT/"results"/base.JOB
        assert json.loads((prev/"result.json").read_bytes())["windows"]==17
        out=ROOT/"results"/JOB
        out.mkdir(exist_ok=False)
        shutil.copy(PLAN,out/"protocol.json")
        build_family(out)
        cpus=engine.lanes(8)
        engine.save(out/"build.json",dict(binary=engine.digest(out/"reveal-probe"),cpus=cpus,
                compiler=subprocess.check_output(["c++","--version"],text=True).splitlines()[0]))
        def lane(j):
            results=[]
            for i in range(j,len(p["cases"]),len(cpus)):
                row=base.measure(out,i,p["cases"][i],cpus[j],p)
                if (out/str(i)/"roots.txt").read_bytes()!=(prev/str(i)/"roots.txt").read_bytes():
                    raise ValueError(f"original frozen-eager root receipt differs for {i}")
                results.append(row)
            return results
        with ThreadPoolExecutor(max_workers=len(cpus)) as ex:
            rows=[r for batch in ex.map(lane,range(len(cpus))) for r in batch]
        engine.save(out/"result.json",base.summarize(sorted(rows,key=lambda r:r["case"])))


if __name__=="__main__":
    if sys.argv[1:]==["--register"]:register()
    else:run()
