"""Matched playing grid for two ways of spending a faster v7 engine's clock."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import shutil
from statistics import mean
import subprocess
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from benchmarks.v7_fresh_grid import study as base

field, engine = base.field, base.engine


def build(plan, out):
    parent = ROOT / plan["previousStudy"]
    receipt = field.read(parent / "build.json")
    src = out / "sources"
    shutil.copytree(parent / "sources", src)
    assert {p.name: engine.digest(p) for p in src.iterdir() if p.is_file()} == receipt["sources"]
    path = src / "search.hpp"
    code = path.read_text()
    anchor = "    std::pair<Move,Metrics> solve("
    code = engine.replace_once(code, anchor, (HERE / "extra.inc").read_text() + "\n" + anchor)
    anchor = "        if(!seen)stable.assign(actual->actions.size(),false);"
    code = engine.replace_once(code, anchor, """
        const char* setting=std::getenv("FOGITOS_EXTRA_MODE");
        const char* allowance=std::getenv("FOGITOS_EXTRA_MS");
        std::string mode=setting?setting:"";
        int ms=allowance?std::stoi(allowance):0;
        ExtraWork work;
        size_t ordinaryChoice=0;
        if(!mode.empty() && parallel && !rounds){
            auto mask=seen?stable:std::vector<bool>(actual->actions.size(),false);
            auto ordinary=purified(actual->rm.strategy,mask,pmax==0.);
            auto pairedRng=rng;
            ordinaryChoice=pmax==0.?draw(ordinary,pairedRng):
                size_t(std::max_element(ordinary.begin(),ordinary.end())-ordinary.begin());
            work=spend_extra(history,mode,ms,record_support);
        }
""" + anchor)
    anchor = 'Metrics m;m.text("implementation","cpp");'
    path.write_text(engine.replace_once(code, anchor, anchor + """
        if(!mode.empty()){
            m.text("extraMode",mode);m.set("extraMs",ms);m.set("extraBudget",work.budget);
            m.set("extraSeconds",work.elapsed);m.set("extraPasses",work.passes);
            m.set("extraOpponentNodes",work.opponentNodes);m.set("extraAnswerNodes",work.answerNodes);
            m.flag("extraChanged",work.passes && choice!=ordinaryChoice);
        }"""))
    subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", src/"brain.cpp", "-o", out/"brain"], check=True)
    return dict(brain=engine.digest(out/"brain"), parentBrain=receipt["brain"],
                sources={p.name: engine.digest(p) for p in src.iterdir() if p.is_file()})


def qualify(plan, out):
    from benchmarks.v7_search_work.mechanics import check
    receipt = build(plan, out)
    field.save(out/"mechanics.json", check(plan, out/"brain", ROOT/plan["stockfish"], ROOT/plan["modelPython"]))
    return receipt


def roster(plan):
    rows = [dict(row, method=method, extraMs=ms, id=row["id"].replace("challenger", f"{method}-{ms}"))
            for row in field.fixture(plan, "match") if row["arm"] == "challenger"
            for method in plan["methods"] for ms in plan["extraMs"]]
    assert len(rows) == len({r["id"] for r in rows}) == 400
    return rows


def command(plan, spec, side, out, dest):
    if side != spec["color"]:
        return base.original_command(plan, spec, side, out, dest)
    args = field.jobs.actor(plan, dest/(side+".jsonl"), spec[side+"Seed"], out/"brain")
    args[1:1] = ["FOGITOS_EXACT_BELIEF=1", "FOGITOS_EXTRA_MODE="+spec["method"],
                 "FOGITOS_EXTRA_MS="+str(spec["extraMs"])]
    return [*args, "--laboratory"]


def game(plan, dest):
    base.ready(plan, dest)
    with patch.object(field, "command", command):
        field.play(plan, dest)
    row = field.read(dest/"audited.json")
    usage = Counter()
    for side in field.SIDES:
        log = dest/(side+".jsonl.gz")
        if not log.exists():
            assert row["forfeit"]
            continue
        with gzip.open(log, "rt") as stream:
            for turn in map(json.loads, stream):
                if side != row["color"]:
                    assert "extraMode" not in turn
                    continue
                if "beliefSeconds" in turn:
                    assert turn["combinedBelief"]
                if turn["decisionSource"] != "search":
                    assert not turn.get("extraSeconds", 0)
                    continue
                assert turn["tacticalEnabled"] and turn["extraMode"] == row["method"]
                assert turn["extraMs"] == row["extraMs"] and 0 <= turn["extraBudget"] <= row["extraMs"]/1000 + 1e-8
                if row["method"] == "refine":
                    assert turn["extraOpponentNodes"] == turn["extraAnswerNodes"] == 0
                usage.update(searchTurns=1, activeTurns=int(turn["extraBudget"] > 0),
                             extraSeconds=turn["extraSeconds"], extraPasses=turn["extraPasses"],
                             extraBudget=turn["extraBudget"], changedTurns=int(turn["extraChanged"]),
                             opponentNodes=turn["extraOpponentNodes"], answerNodes=turn["extraAnswerNodes"],
                             overrunSeconds=max(0, turn["extraSeconds"]-turn["extraBudget"]))
    row["usage"] = dict(usage)
    field.save(dest/"audited.json", row)
    if row["forfeit"] and (row["plies"] == 0 or "startup" in row["reason"].lower()):
        field.save(ROOT/plan["output"]/"startup-failures"/(row["id"]+".json"), row)


def summarize(plan, specs, rows):
    expected = {s["id"]: s for s in specs}
    assert len(rows) == len({r["id"] for r in rows}) == len(expected) == 400
    assert all(all(row[k] == v for k, v in expected[row["id"]].items()) for row in rows)
    def interval(values):
        rng = random.Random(plan["bootstrapSeed"])
        draws = sorted(sum(rng.choices(values,k=len(values)))/len(values) for _ in range(20000))
        return [draws[499],draws[19499]]
    arms, scores = {}, {}
    for method in plan["methods"]:
        for ms in plan["extraMs"]:
            sample = [r for r in rows if (r["method"],r["extraMs"]) == (method,ms)]
            bykey = {(r["seed"],r["color"]):r["points"] for r in sample}
            seeds = sorted({s for s,c in bykey})
            assert len(sample) == len(bykey) == 50 and len(seeds) == 25
            score = [mean(bykey[s,c] for c in field.SIDES) for s in seeds]
            key = f"{method}-{ms}"
            scores[key] = score
            usage = Counter()
            for r in sample:
                usage.update(r["usage"])
            seats = [r["seats"][r["color"]] for r in sample if r["color"] in r["seats"]]
            arms[key] = dict(games=len(sample),points=sum(bykey.values()),score95=interval(score),
                             wdl=[sum(p==v for p in bykey.values()) for v in (1,.5,0)],
                             byColor={c:sum(bykey[s,c] for s in seeds) for c in field.SIDES},
                             forfeits=[dict(id=r["id"],side=r["forfeit"],reason=r["reason"]) for r in sample if r["forfeit"]],
                             fallbackTurns=sum(t["fallbackTurns"] for t in seats),
                             meanEndClock=mean(t["endClock"] for t in seats) if seats else None, usage=dict(usage))
    contrasts = {}
    for ms in plan["extraMs"]:
        delta = [r-f for r,f in zip(scores[f"reply-{ms}"],scores[f"refine-{ms}"])]
        contrasts[ms] = dict(replyMinusRefine=mean(delta),paired95=interval(delta))
    candidates = [key for key,a in arms.items() if a["points"]>=30 and not a["forfeits"]
                  and a["usage"].get("extraPasses",0)>0
                  and (key.startswith("refine") or a["usage"].get("answerNodes",0)>0)]
    nominee = min(candidates,key=lambda k:(-arms[k]["points"],int(k.split("-")[1]),k)) if candidates else None
    return dict(games=400,arms=arms,pairedContrasts=contrasts,exploratoryNominee=nominee)


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    plan = field.read(path)
    limit = field.bank.shared.limited_bot
    with patch.object(field.bank.shared, "limited_bot", lambda parent,d,n,log:limit(parent,d,1,log)):
        if len(sys.argv) == 2:
            with field.bank.compute_slot(plan["id"]), patch.multiple(
                    base, build=qualify, roster=roster, summarize=summarize, __file__=__file__):
                base.run(plan, path)
        elif sys.argv[2] == "--lane":
            with patch.object(field.prior.isolated_bank_study, "ObservedStops", field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
        else:
            if len(list((ROOT/plan["output"]/"startup-failures").iterdir())) >= plan["startupFailureHold"]:
                raise RuntimeError("Repeated startup failures; holding admissions")
            game(plan, Path(sys.argv[2]))
