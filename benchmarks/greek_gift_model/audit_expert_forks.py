"""Reconstruct the archived forks from both private views and count only paired terminal results."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
from statistics import mean

from benchmarks.greek_gift_model.prepare_defense import ROOT, compute_slot, hash_file, read, save
import referee

NAME = "sketch5-v7-expert-choice-forks-2026-11-22-v1"
BASE = ROOT/"results"/NAME
PLAN = ROOT/"benchmarks/plans"/(NAME+".json")
SIDES = ("white","black")


def score(result, side):
    return .5 if result=="1/2-1/2" else float((result=="1-0")==(side=="white"))


def check_game(case, file, action, expected):
    with gzip.open(file,"rt") as stream:
        game = json.load(stream)
    result, frames = game["outcome"], game["frames"]
    assert result == expected
    ply = case["ply"]
    assert frames[:ply+1] == case["prefix"] and frames[ply+1]["move"]==action
    assert frames[ply+1]["clocks"] == case["postDecisionClocks"] and len(game["trace"])+1 == len(frames)
    b = referee.FowBoard()
    reps=Counter({referee.position_key(b):1})
    for i, trace in enumerate(game["trace"]):
        before, after = frames[i:i+2]
        who=int(not b.turn)
        assert referee.outcome(b,reps) is None and trace["side"]==SIDES[who]
        assert trace["ply"]==i and trace["move"]==after["move"] and trace["move"] in {m.uci() for m in referee.fow_moves(b)}
        if i>ply:
            assert abs(trace["bank"]-before["clocks"][who])<2e-6
        b.push(b.parse_uci(trace["move"]))
        reps[referee.position_key(b)] += 1
        assert after==referee.make_frame(b,after["clocks"],trace["move"])
        assert after["clocks"][1-who]==before["clocks"][1-who] and 0 < after["clocks"][who] <= before["clocks"][who]+2.00001
    if not result.get("failedSide"):
        assert referee.outcome(b,reps)==(result["result"],result["reason"])
        assert all(abs(x-y)<2e-6 for x,y in zip(game["endClocks"],frames[-1]["clocks"],strict=True))
    else:
        assert result["result"]==("0-1" if result["failedSide"]=="white" else "1-0")
    return score(result["result"],case["side"]), dict(pliesAfter=len(frames)-ply-2, reason=result["reason"],
        forfeit=result.get("failedSide"), secondMove=frames[ply+2]["move"] if len(frames)>ply+2 else None)


def report():
    plan=read(PLAN)
    assert hash_file(BASE/"protocol.json")==hash_file(PLAN) and hash_file(BASE/"brain")==read(BASE/"build.json")["brain"]
    roster=read(ROOT/plan["roster"])["cases"]
    assert len({r["id"] for r in roster})==len({str(r["opening"]) for r in roster})==24
    qual=[json.loads(l) for l in (BASE/"qualification-closed.jsonl").read_text().splitlines()]
    assert len(qual)==2 and all(r["ok"] for r in qual)
    for idx in range(2):
        receipt=read(BASE/"qualification"/str(idx)/"pair-0.json")["arms"]
        for key in ("outcome","moves","postDecisionClocks","probes"):
            assert receipt["native"][key]==receipt["expert"][key]
    groups=[]
    for i,case in enumerate(roster):
        dest=BASE/"forks"/str(i)
        if not (dest/"endpoint.json").is_file():
            continue
        endpoint=read(dest/"endpoint.json")
        assert endpoint["ply"]==case["ply"] and endpoint["id"]==case["id"]
        pair_scores=[]
        for rep,seed in enumerate(case["futureSeeds"]):
            pairfile=dest/f"pair-{rep}.json"
            if not pairfile.is_file():
                continue
            packet=read(pairfile)
            assert packet["seed"]==seed
            arms=packet["arms"]
            assert arms["expert"]["probes"]==arms["native"]["probes"]
            for x,y in zip(arms["native"]["snapshot"],arms["expert"]["snapshot"],strict=True):
                assert x["workers"]==y["workers"] and x["seq"]==y["seq"]
            scores,examples={},{}
            for arm in ("expert","native"):
                assert arms[arm]["postDecisionClocks"]==case["postDecisionClocks"]
                scores[arm],examples[arm]=check_game(case,dest/f"r{rep}-{arm}.json.gz",case[arm],arms[arm]["outcome"])
            pair_scores.append(dict(rep=rep, scores=scores, branches=examples))
        if pair_scores:
            groups.append(dict(index=i,id=case["id"],side=case["side"],expert=case["expert"],native=case["native"],
                               refreshed=endpoint["prefix"][-1]["choice"], pairs=pair_scores))
    def totals(rows):
        pairs=[p for r in rows for p in r["pairs"]]
        return dict(origins=len(rows), pairs=len(pairs), expert=sum(p["scores"]["expert"] for p in pairs),
                    native=sum(p["scores"]["native"] for p in pairs),forfeits=sum(bool(a["forfeit"]) for p in pairs for a in p["branches"].values()))
    all_scores=totals(groups)
    finished=(BASE/"result.json").is_file()
    result=dict(registeredOrigins=24, registeredPairs=48, terminalJob=finished,
                all=all_scores, bySide={s:totals([r for r in groups if r["side"]==s]) for s in SIDES},
                refreshedMatchedNative=totals([r for r in groups if r["refreshed"]==r["native"]]),
                refreshedMatchedExpert=totals([r for r in groups if r["refreshed"]==r["expert"]]),
                refreshedChoseThird=totals([r for r in groups if r["refreshed"] not in (r["native"],r["expert"])]))
    if finished and read(BASE/"result.json").get("status")=="complete":
        summary=read(BASE/"result.json")
        assert summary["games"]==all_scores["pairs"]*2==96 and len(groups)==24
        for side in ("native","expert"):
            assert summary["points"][side]==all_scores[side]
        assert len(summary["forfeits"])==all_scores["forfeits"]
        # The registered runner draws bootstrap indices in the scheduler's completion order.
        ids=[json.loads(line)["row"]["id"] for line in (BASE/"forks-closed.jsonl").read_text().splitlines()]
        by_id={r["id"]:r for r in groups}
        assert len(ids)==len(by_id) and set(ids)==set(by_id)
        strata=[[mean(p["scores"]["expert"]-p["scores"]["native"] for p in by_id[gid]["pairs"])
                 for gid in ids if by_id[gid]["side"]==s] for s in SIDES]
        rng=random.Random(2472171251)
        boot=sorted(mean(rng.choices(strata[0],k=12)+rng.choices(strata[1],k=12)) for _ in range(4000))
        interval=[boot[99],boot[3899]]
        assert summary["interval"]==interval
        gate=not all_scores["forfeits"] and mean(map(mean,strata))>=.08 and min(map(mean,strata))>0 and interval[0]>0
        assert summary["advance"]==gate
        result.update(interval=interval,advance=gate)
    # Each distinct completed-pair snapshot has its own name even when partial jobs publish out of order.
    from hashlib import sha256
    stamp=sha256(json.dumps(groups,sort_keys=True).encode()).hexdigest()[:10]
    save(BASE/f"independent-{'final' if finished else 'partial'}-{all_scores['pairs']}-{stamp}.json", dict(result, origins=groups))
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    with compute_slot("Verify paired Greek Gift move substitutions against complete referee histories"):
        report()
