"""Paired full-turn Mac qualification after native warm-start and restoration checks."""
from pathlib import Path
from statistics import median
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compiled_reach.frozen_frontier_build import BASE,WORK,OUT
from benchmarks.compiled_reach.wide_build import CONFIG
from benchmarks.submission_composition.study import read,save,sha


def run(mode,dest,*args):
    native=BASE/"fast/native" if mode=="off" else WORK/"native"
    probe=Path(__file__).with_name("frozen_frontier_probe.py")
    with dest.with_suffix(".log").open("x") as log:
        subprocess.run([sys.executable,"-B",probe,native,mode,dest,*args],
                       check=True,stdout=log,stderr=subprocess.STDOUT,timeout=180)
    return read(dest)


def main():
    (WORK/"package").symlink_to(BASE/"package",target_is_directory=True)
    contracts=run("contracts",OUT/"contract.json")
    assert contracts["defaultOffHashes"] and contracts["restored"]
    cases=sorted((ROOT/CONFIG["inputs"]).glob("case-*/private.json"))
    assert len(cases)==16
    pairs=[]
    for i,case in enumerate(cases):
        pair={}
        for mode in (("on","off") if i%2 else ("off","on")):
            dest=OUT/f"case-{i:02}-{mode}.json"
            pair[mode]=run(mode,dest,case)
        original=read(ROOT/f"results/wide-refine-608-mac-v1/case-{i:02}-fastRefine128.json")
        for k in ("caseHash","rootHash","size","digest","legal"):
            assert pair["on"][k]==pair["off"][k]==original[k],(i,k)
        pairs.append(pair)
    full=[q for q in pairs if q["on"]["size"]>=128]
    ratios=[q["on"]["decisionSeconds"]/q["off"]["decisionSeconds"] for q in full]
    clean=all(r["error"] is None and not r["guardIncomplete"] and r["move"] in r["legal"] and
              not r["uci"]["hardKills"] and not r["uci"]["restarts"] for q in pairs for r in q.values())
    active=sum(bool(q["on"]["removedEdges"]) for q in full)
    joint=sum(q["on"]["rootCount"]==128 and q["on"]["iterations"]>=608 for q in full)
    r=dict(cases=len(pairs),full=len(full),joint=joint,clean=clean,activated=active,
           medianTimeRatio=median(ratios),medianTime={m:median(q[m]["decisionSeconds"] for q in full) for m in ("on","off")},
           changedMoves=sum(q["on"]["move"]!=q["off"]["move"] for q in pairs),
           medianRemoved=median(q["on"]["removedEdges"] or 0 for q in full),
           protocol=sha(ROOT/"benchmarks/plans/frozen-frontier-live-mac-2026-11-17-v1.json"),
           passed=clean and joint==len(full) and active>=4 and median(ratios)<=.95)
    save(OUT/"review.json",r)
    print(r)


if __name__=="__main__":
    main()
