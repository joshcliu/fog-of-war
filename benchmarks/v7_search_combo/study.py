"""Replay three frozen timing settings and test two additive schedules."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import shutil
import subprocess
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from benchmarks.v7_search_work import study as original

base, field, engine = original.base, original.field, original.engine
screen_command = original.command


def build(plan, out):
    parent = ROOT / plan["timingScreen"]
    receipt = field.read(parent/"build.json")
    assert engine.digest(parent/"brain") == receipt["brain"]
    src = out/"sources"
    shutil.copytree(parent/"sources", src)
    assert {p.name: engine.digest(p) for p in src.iterdir() if p.is_file()} == receipt["sources"]
    path = src/"search.hpp"
    code = path.read_text()
    replace = engine.replace_once
    anchor = "    size_t passes = 0, opponentNodes = 0, answerNodes = 0;"
    code = replace(code, anchor, anchor + """
    double replyBudget = 0, tailBudget = 0, replySeconds = 0, tailSeconds = 0;
    size_t tailPasses = 0;""")
    code = replace(code, "int ms, Record record) {", "int ms, Record record, double ceiling = infinity) {")
    anchor = "    if (work.budget < .025)"
    code = replace(code, anchor, "    work.budget = std::min(work.budget, ceiling);\n"+anchor)
    anchor = "    std::pair<Move,Metrics> solve("
    code = replace(code, anchor, (HERE/"combined.inc").read_text()+"\n"+anchor)
    code = replace(code, "work=spend_extra(history,mode,ms,record_support);",
                   'work=mode=="combo" ? spend_combined(history,ms,record_support) : spend_extra(history,mode,ms,record_support);')
    anchor = 'm.text("extraMode",mode);'
    path.write_text(replace(code, anchor, """
            if(mode=="combo"){
                m.set("replyPhaseBudget",work.replyBudget);m.set("tailBudget",work.tailBudget);
                m.set("replyPhaseSeconds",work.replySeconds);m.set("tailSeconds",work.tailSeconds);
                m.set("tailPasses",work.tailPasses);
            }
            """+anchor))
    subprocess.run(["c++","-std=c++17","-O3","-pthread",src/"brain.cpp","-o",out/"brain"],check=True)
    return dict(brain=engine.digest(out/"brain"), screenBrain=receipt["brain"],
                sources={p.name:engine.digest(p) for p in src.iterdir() if p.is_file()})


def qualify(plan, out):
    from benchmarks.v7_search_combo.mechanics import check
    receipt = build(plan,out)
    field.save(out/"combo-mechanics.json",check(plan,out/"brain",ROOT/plan["stockfish"],ROOT/plan["modelPython"]))
    return receipt


def roster(plan):
    rows = [dict(r,method=mode,extraMs=ms,id=r["id"].replace("challenger",f"{mode}-{ms}"))
            for r in field.fixture(plan,"match") if r["arm"]=="challenger"
            for mode,ms in plan["settings"]]
    assert len(rows)==len({r["id"] for r in rows})==500
    return rows


def command(plan, spec, side, out, dest):
    if side==spec["color"] and spec["method"]!="combo":
        out = ROOT/plan["timingScreen"]
    return screen_command(plan,spec,side,out,dest)


def game(plan, dest):
    with patch.object(original,"command",command):
        original.game(plan,dest)
    row=field.read(dest/"audited.json")
    if row["method"]!="combo":
        return
    log=dest/(row["color"]+".jsonl.gz")
    if log.exists():
        with gzip.open(log,"rt") as stream:
            usage=Counter(row["usage"])
            for t in map(json.loads,stream):
                if t["decisionSource"]!="search":
                    continue
                assert abs(t["replyPhaseBudget"]+t["tailBudget"]-t["extraBudget"]) < 1e-7
                assert 0 <= t["tailPasses"] <= t["extraPasses"]
                assert t["tailBudget"] <= (row["extraMs"]-2000)/1000 + 1e-6
                usage.update(tailPasses=t["tailPasses"],turnsWithTailPass=int(t["tailPasses"]>0),
                             tailSeconds=t["tailSeconds"],replyPhaseSeconds=t["replyPhaseSeconds"])
            row["usage"]=dict(usage)
        field.save(dest/"audited.json",row)


def summarize(plan, specs, rows):
    expected={s["id"]:s for s in specs}
    assert len(rows)==len({r["id"] for r in rows})==len(expected)==500
    assert all(all(r[k]==v for k,v in expected[r["id"]].items()) for r in rows)
    seeds=sorted({r["seed"] for r in rows})
    assert len(seeds)==len({tuple(r["opening"]) for r in rows})==50

    def interval(values):
        rng=random.Random(plan["bootstrapSeed"])
        draws=sorted(sum(rng.choices(values,k=50))/50 for _ in range(20000))
        return [draws[499],draws[19499]]

    arms, scores={}, {}
    for method,ms in plan["settings"]:
        key=f"{method}-{ms}"
        sample=[r for r in rows if (r["method"],r["extraMs"])==(method,ms)]
        cells={(r["seed"],r["color"]):r["points"] for r in sample}
        assert len(sample)==len(cells)==100
        scores[key]=[sum(cells[s,c] for c in field.SIDES)/2 for s in seeds]
        ci=interval(scores[key])
        points=sum(cells.values())
        faults=[dict(game=r["id"],side=r["forfeit"],reason=r["reason"]) for r in sample if r["forfeit"]]
        usage=Counter()
        for r in sample:
            usage.update(r["usage"])
            usage["fallbackTurns"]+=r["seats"].get(r["color"],{}).get("fallbackTurns",0)
        active=usage["extraPasses"]>0 and (method=="refine" or usage["answerNodes"]>0)
        active=active and (method!="combo" or usage["tailPasses"]>0)
        arms[key]=dict(games=100,points=points,score95=ci,forfeits=faults,usage=dict(usage),
                       wdl=[sum(v==p for v in cells.values()) for p in (1,.5,0)],
                       byColor={c:sum(cells[s,c] for s in seeds) for c in field.SIDES},
                       meetsHeadToHeadThreshold=bool(points>=60 and ci[0]>.5 and not faults and active))
    contrasts={}
    for left,right in plan["pairedContrasts"]:
        delta=[a-b for a,b in zip(scores[left],scores[right])]
        contrasts[left+" minus "+right]=dict(difference=sum(delta)/50,paired95=interval(delta))
    return dict(games=500,arms=arms,pairedContrasts=contrasts,primary=plan["primary"],
                primaryConfirmed=arms[plan["primary"]]["meetsHeadToHeadThreshold"])


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=field.read(path)
    limit=field.bank.shared.limited_bot
    with patch.object(field.bank.shared,"limited_bot",lambda parent,d,n,log:limit(parent,d,1,log)):
        if len(sys.argv)==2:
            with field.bank.compute_slot(plan["id"]),patch.multiple(
                    base,build=qualify,roster=roster,summarize=summarize,__file__=__file__):
                base.run(plan,path)
        elif sys.argv[2]=="--lane":
            with patch.object(field.prior.isolated_bank_study,"ObservedStops",field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
        else:
            if len(list((ROOT/plan["output"]/"startup-failures").iterdir()))>=plan["startupFailureHold"]:
                raise RuntimeError("Repeated startup failures; holding further admissions")
            game(plan,Path(sys.argv[2]))
