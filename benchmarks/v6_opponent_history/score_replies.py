"""Estimate how much board-specific action selection changes a one-ply native evaluation."""
import json
from pathlib import Path
import statistics
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock.study import save,sha


def comparison(a,b,p):
    assert a.keys()==b.keys()
    blended={m:(1-p)*a[m]+p*b[m] for m in a}
    separate=(1-p)*max(a.values())+p*max(b.values())
    gap=separate-max(blended.values())
    assert gap >= -1e-12
    best=lambda values: sorted(m for m in values if abs(values[m]-max(values.values()))<1e-12)
    return dict(gap=max(0.,gap),shared=best(blended),path=best(a),sibling=best(b))


def run():
    planfile=ROOT/"benchmarks/plans/local-v6-sibling-reply-values-2026-11-21.json"
    plan=json.loads(planfile.read_bytes())
    for f,digest in plan["pins"].items():assert sha(ROOT/f)==digest
    cases=json.loads((ROOT/plan["evidence"]).read_bytes())["cases"]
    keys=[]; paths=[]
    for row in cases:
        for kind,pair in row["examples"].items():
            keys.append((row["game"],kind))
            paths.extend([pair["path"],pair["other"]])
    cpp=Path(__file__).with_name("reply_values.cpp")
    with TemporaryDirectory() as tmp:
        exe=Path(tmp)/"reply-values"
        subprocess.run(["c++","-O3","-std=c++17","-pthread","-I",ROOT/plan["sources"],cpp,"-o",exe],check=True)
        result=subprocess.run([exe,ROOT/plan["engine"]],input="".join(" ".join(path)+"\n" for path in paths),
                              text=True,check=True,capture_output=True,timeout=300)
    values=[]
    for line in result.stdout.splitlines():
        fields=line.split()
        assert fields and len(fields)%2==0
        values.append(dict(zip(fields[::2],map(float,fields[1::2]),strict=True)))
    assert len(values)==len(paths)
    rows=[dict(game=game,kind=kind,balanced=comparison(values[2*i],values[2*i+1],.5),
               lightSibling=comparison(values[2*i],values[2*i+1],.1),menus=values[2*i:2*i+2])
          for i,(game,kind) in enumerate(keys)]
    report={}
    for kind in ("wholeHistory","currentViewOnly"):
        group=[r for r in rows if r["kind"]==kind]
        gaps=[r["balanced"]["gap"] for r in group]
        report[kind]=dict(count=len(group),distinctBest=sum(g>1e-10 for g in gaps),
                          medianGap=statistics.median(gaps),meanGap=statistics.mean(gaps),
                          maxGap=max(gaps),over002=sum(g>=.02 for g in gaps))
    out=ROOT/plan["output"]
    if out.exists():raise FileExistsError(out)
    save(out,dict(cases=rows,report=report,plan=sha(planfile),code=sha(Path(__file__)),probe=sha(cpp)))
    print(report)


if __name__=="__main__":
    with compute_slot("v6 witnessed private-history reply prices"):run()
