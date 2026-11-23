"""Test exact clock-set successor generation and bounded materialization against native engines."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
from benchmarks.v7_clock_groups.census import HERE, ROOT, FROZEN, compute_slot, reference, replace

from benchmarks.v7_clock_groups.patch_engine import grouped
def run():
    out=ROOT/"results/local-v7-grouped-filter-2026-11-22-v1";out.mkdir(exist_ok=False)
    (out/"protocol.json").write_bytes((HERE/"prototype.json").read_bytes())
    raw=FROZEN.read_text()
    util=(ROOT/"benchmarks/v6_compact_reserve/probe.cpp").read_text().split("void check_codec")[0]
    rows=[]
    with tempfile.TemporaryDirectory() as tmp:
        tmp=Path(tmp); run_env=dict(os.environ,FOGITOS_CLOCK_GROUPS="1")
        for arm,src in (("native",raw),("groups",grouped(raw))):
            p=tmp/(arm+".cpp");p.write_text(src+"\n"+util+(HERE/"probe.inc").read_text())
            subprocess.run(["c++","-O3","-std=c++17",p,"-o",tmp/arm],check=True)
        oracle=raw[raw.index("int fb_observe("):raw.index("int fb_move(")].replace("int fb_observe(","int oracle_observe(")
        rules=tmp/"rules.cpp";rules.write_text(grouped(raw,1)+oracle+'\n#include <iostream>\n'+(HERE/"rules.inc").read_text())
        subprocess.run(["c++","-O3","-std=c++17",rules,"-o",tmp/"rules"],check=True)
        contract=subprocess.run([tmp/"rules"],text=True,capture_output=True,env=run_env,check=True)
        (out/"rules.json").write_text(contract.stdout)
        plan=json.loads((ROOT/"results/local-v6-cold-reserve-2026-11-20-v1/protocol.json").read_bytes())
        for i,c in enumerate(plan["cases"]):
            order=("v7","groups","oracle") if i%2==0 else ("groups","v7","oracle")
            for arm in order:
                file=tmp/"worlds.bin"
                result=subprocess.run([tmp/("groups" if arm=="groups" else "native"),c["side"],str(c["salt"]),
                    "6000000" if arm=="oracle" else "4000000",file],text=True,env=run_env,
                    input=reference.transcript(c),capture_output=True,check=True,timeout=420)
                row=json.loads(result.stdout)
                assert file.stat().st_size==93*(row["active"]+row["spare"])
                row.update(case=c["id"],arm=arm,sha=reference.checksum(file));rows.append(row)
                with (out/"closed.jsonl").open("a") as f:f.write(json.dumps(row)+"\n")
                print(c["id"],arm,row["active"],round(row["seconds"],2),flush=True)
    checks=[]
    for c in plan["cases"]:
        by={r["arm"]:r for r in rows if r["case"]==c["id"]}
        g=by["groups"]; ref=by["v7"] if g["sampled"] else by["oracle"]
        assert g["sha"]==ref["sha"] and g["children"]==ref["children"]
        checks.append(dict(case=c["id"],expanded=g["active"],exact=not g["sampled"],time=g["seconds"]/by["v7"]["seconds"],rss=g["rss"]/by["v7"]["rss"]))
    rat=sum(r["seconds"] for r in rows if r["arm"]=="groups")/sum(r["seconds"] for r in rows if r["arm"]=="v7")
    passed=sum(r["exact"] for r in checks)>=2 and rat<=1.25 and all(r["time"]<=1.6 and r["rss"]<=1.5 for r in checks)
    reference.save(out/"result.json",dict(passes=passed,timeRatio=rat,checks=checks,rules=json.loads(contract.stdout)))
if __name__=="__main__":
    with compute_slot("Test an exact clock-grouped v7 filter on cap crossings"):run()
