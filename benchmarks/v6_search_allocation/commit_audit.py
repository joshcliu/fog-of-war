"""Inspect how the raw solver distribution becomes a played move after a targeted slice."""
from collections import Counter
import json
from math import isclose
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch

from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_search_allocation import midturn_contract as clone
from benchmarks.v6_search_allocation.build_midturn import build

ROOT = Path(__file__).resolve().parents[2]


def classify(row, target):
    raw, stable, played = row["solverPolicy"], row["stableAtCommit"], row["strategy"]
    assert set(raw) == set(stable) and played.keys() <= raw.keys() and target in raw
    assert all(0 <= v <= 1.+1e-10 for v in raw.values()) and isclose(sum(raw.values()), 1., abs_tol=1e-8)
    ranked = sorted(row["actionOrder"], key=lambda m: -raw[m])
    assert set(ranked) == set(raw) and len(ranked) == len(raw)
    leader = ranked[0]
    expected = {leader: 1.}
    if row["pmax"] == 0.:
        others = [m for m in ranked[1:] if stable[m] and raw[m] > 0.][:2]
        expected = {m: raw[m] for m in others}
        expected[leader] = 1. - sum(expected.values())
    assert expected.keys() == played.keys() and all(isclose(p, played[m], abs_tol=1e-8) for m,p in expected.items())
    if target in played:
        return "published"
    if raw[target] == 0:
        return "zero solver mass"
    if row["pmax"] != 0:
        return "positive solver mass, deterministic safety rule"
    if not stable[target]:
        return "positive solver mass, unstable support"
    return "positive solver mass, outside top three"


def run(path):
    p=read(path)
    for name,h in p["pins"].items():
        if sha(ROOT/name)!=h:raise ValueError(name)
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    try:
        build(ROOT/p["base"],out)
        src=out/"sources"
        header=src/"search.hpp"
        needle='m.set("mixedActions",std::count_if(played.begin(),played.end(),[](double p){return p>0;}));'
        telemetry='''if (midturn) {
            Metrics raw, support;
            std::string order="[";
            for (size_t i=0; i<played.size(); ++i) {
                const auto move=uci(actual->actions[i]);
                raw.set(move, actual->rm.strategy[i]); support.flag(move, stable[i]);
                if (i) order += ",";
                order += quote(move);
            }
            m.fields["actionOrder"]=order + "]";
            m.fields["solverPolicy"]=raw.json(); m.fields["stableAtCommit"]=support.json();
        }
        '''
        header.write_text(replace(header.read_text(),needle,telemetry+needle))
        binary=out/"instrumented"
        subprocess.run(["c++","-std=c++17","-pthread","-O3",src/"brain.cpp","-o",binary],check=True)
        save(out/"build.json",dict(original=sha(out/"brain"),instrumented=sha(binary)))
        totals={k:Counter() for k in ("leader","challenger")}
        examples=[]
        for d,case in enumerate(p["cases"]):
            private=read(ROOT/case["boundary"])
            wire=out/(case["id"]+"-wire.json")
            save(wire,dict(privateWire=private["privateWire"],ownMoves=private["privateOwnMoves"]))
            spec=dict(id=case["id"],input=str(wire.relative_to(ROOT)),side=case["side"])
            with patch.object(clone,"KEYS",clone.KEYS+("solverPolicy","stableAtCommit","actionOrder","pmax")):
                fixed=clone.compare_case(p,spec,binary,12,case["seed"]) if d<2 else None
                timed=clone.compare_case(p,spec,binary,0,case["seed"])
            if fixed:
                ordinary=clone.compare_case(p,spec,out/"brain",12,case["seed"])
                for k,arm in ordinary["branches"].items():
                    assert all(arm[key]==fixed["branches"][k][key] for key in (*clone.KEYS,"allocationDigest"))
            row={}
            for arm in ("leader","challenger"):
                b=timed["branches"][arm]
                target=b["targetMove"]
                direct=classify(b,target)
                control=classify(timed["branches"]["parent"],target)
                row[arm]=dict(target=target,reason=direct,ordinaryReason=control,raw=b["solverPolicy"][target],
                              published=b["strategy"].get(target,0.),choice=b["choice"],expansions=b["targetCompleted"])
                totals[arm][direct]+=1
            save(out/(case["id"]+".json"),dict(result=row,states=timed,fixedWorkParity=bool(fixed)))
            examples.append(dict(id=case["id"],results=row))
            print("closed",case["id"],flush=True)
        save(out/"summary.json",dict(cases=len(examples),fixedWorkParityCases=2,counts=totals,examples=examples))
        print(totals,flush=True)
    except BaseException as exc:
        save(out/"failure.json",dict(error=repr(exc)))
        raise


if __name__=="__main__":
    with compute_slot("Native raw versus final policies at real Fogitos allocation boundaries"):
        run(Path(sys.argv[1]))
