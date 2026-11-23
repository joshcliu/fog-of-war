"""Fix input prefixes before running the order-preserving cache and native reference."""
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import tempfile
from benchmarks.v7_geometry_cache.patch import HERE,cached
from benchmarks.v7_bulk_overflow.diagnostic import ROOT,FROZEN,reference,compute_slot
def run():
    out=ROOT/"results/local-v7-geometry-cache-2026-11-22-v1";out.mkdir(exist_ok=False)
    (out/"protocol.json").write_bytes((HERE/"qualification.json").read_bytes())
    dev={c["id"] for c in json.loads((ROOT/"results/local-v6-cold-reserve-2026-11-20-v1/protocol.json").read_bytes())["cases"]}
    cases=[];counts=Counter()
    for path in sorted((ROOT/"results/sketch5-obscuro-overflow-fork-2026-11-19-v2/origins").glob("*/fork.json")):
        seed=path.parent.name
        if seed in dev:continue
        data=json.loads(path.read_bytes());side=data["focal"]
        if counts[side]==3:continue
        counts[side]+=1;cases.append(dict(id=seed,side=side,ply=data["ply"],salt=int(data["signature"].split()[2]),prefix=str((path.parent/"prefix.json.gz").relative_to(ROOT))))
    assert len(cases)==6
    reference.save(out/"cases.json",cases)
    raw=FROZEN.read_text();util=(ROOT/"benchmarks/v6_compact_reserve/probe.cpp").read_text().split("void check_codec")[0]
    rows=[]
    with tempfile.TemporaryDirectory() as tmp:
        tmp=Path(tmp)
        env=dict(os.environ,FOGITOS_GEOMETRY_CACHE="1")
        for arm,src in (("native",raw),("cache",cached(raw))):
            p=tmp/(arm+".cpp");p.write_text(src+util+(HERE/"probe.inc").read_text())
            subprocess.run(["c++","-O3","-std=c++17",p,"-o",tmp/arm],check=True)
        oracle=raw[raw.index("int fb_observe("):raw.index("int fb_move(")].replace("int fb_observe(","int oracle_observe(")
        rules=tmp/"rules.cpp";rules.write_text(cached(raw,1)+oracle+'\n#include <iostream>\n'+(ROOT/"benchmarks/v7_clock_groups/rules.inc").read_text())
        subprocess.run(["c++","-std=c++17","-O3",rules,"-o",tmp/"rules"],check=True)
        rules_result=subprocess.run([tmp/"rules"],env=env,capture_output=True,text=True,check=True)
        (out/"rules.json").write_text(rules_result.stdout)
        for i,c in enumerate(cases):
            order=("native","cache") if i%2==0 else ("cache","native")
            sigs=[]
            for arm in order:
                r=subprocess.run([tmp/arm,c["side"],str(c["salt"])],input=reference.transcript(c),env=env,text=True,capture_output=True,timeout=500,check=True)
                total,last,rss=map(float,r.stderr.strip().split())
                row=dict(case=c["id"],arm=arm,whole=total,overflow=last,rss=rss)
                sigs.append(r.stdout);(out/(c["id"]+"-"+arm+".txt")).write_text(r.stdout)
                rows.append(row)
                with (out/"closed.jsonl").open("a") as f:f.write(json.dumps(row)+"\n")
                print(c["id"],arm,round(total,2),flush=True)
            assert sigs[0]==sigs[1],c
    sums=lambda arm,key:sum(r[key] for r in rows if r["arm"]==arm)
    whole=sums("cache","whole")/sums("native","whole")
    last=sums("cache","overflow")/sums("native","overflow")
    pairs=[]
    for c in cases:
        g={r["arm"]:r for r in rows if r["case"]==c["id"]}
        pairs.append(dict(case=c["id"],time=g["cache"]["whole"]/g["native"]["whole"],rss=g["cache"]["rss"]/g["native"]["rss"]))
    result=dict(wholeRatio=whole,overflowRatio=last,cases=pairs,passes=whole<=.90 and last<=.85 and all(r["time"]<=1.1 and r["rss"]<=1.35 for r in pairs))
    reference.save(out/"result.json",result);print(result)
if __name__=="__main__":
    with compute_slot("Check whether clock-equivalent private boards can reuse legal move work before every spill"):run()
