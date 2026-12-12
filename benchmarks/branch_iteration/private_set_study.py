"""Fit an action ranker on private-search traces; seal forecasts on fresh historical decisions."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.branch_iteration.continuation_critic import get_engine
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from research.private_set_ranker import PrivateState, action_features, estimate, scores, CONTROL, BELIEF, HISTORY


def key(data):
    return hashlib.sha256(json.dumps(data, separators=(",",":"), sort_keys=True).encode()).hexdigest()


def trace(path, ply):
    with path.open() as f:
        found = [r for r in map(json.loads,f) if r["ply"] == ply]
    assert len(found)==1, (path,ply)
    return found[0]


def private_input(frames, ply, white):
    color = "white" if white else "black"
    return dict(side=color, observations=[f[color] for f in frames[:ply+1]],
                ownMoves={str(i): frames[i+1]["move"] for i in range(int(not white),ply,2)})


def training_root(study, plan, case, directory):
    if study.startswith("sketch5-private-correction-"):
        return read(directory/"control.json"), directory/"control.json"
    if study.startswith("sketch5-observation-planner-"):
        spec = next(s for s in read(ROOT/"benchmarks/plans/local-observation-planner-2026-11-15-v1.json")["cases"]
                    if s["id"] == case["id"])
        folder = ROOT/spec["directory"]
    elif "folder" in case:
        folder = ROOT/case["folder"]
    else:
        folder = ROOT/"results/sketch5-public-shortlist-origins-2026-11-14-v1"/case["originGame"]/"game"
    game = read(folder/"replay.json")
    color = case["side"]
    if "release" not in game[color].lower():
        return None, None
    # In population-run archives, a release opponent has opponent.jsonl and a
    # release in the candidate seat has candidate.jsonl. The two seats differ in ply parity.
    traces = [f for f in (folder/"opponent.jsonl",folder/"candidate.jsonl") if f.is_file()]
    for f in traces:
        with f.open() as stream:
            for row in map(json.loads,stream):
                if row.get("ply")==case["ply"] and "roots" in row:
                    assert row["move"] == game["frames"][case["ply"]+1]["move"]
                    return row,f
    return None,None


def train(plan, heldout, engine):
    excluded = Counter()
    seen = set()
    rows = []
    pins = {}
    for study in plan["training"]:
        folder = ROOT/"results"/study
        protocol = read(folder/"protocol.json")
        jobs = defaultdict(list)
        for j in protocol["jobs"]:
            if j["opponent"]=="release":
                jobs[j["parent"]].append(j)
        for c in protocol["cases"].values():
            if c.get("split") not in (None,"discovery","train"):
                excluded["unavailable split"]+=1
                continue
            origin = ROOT/protocol["discovery"]/c["id"]
            history = origin/(c["side"]+"-private.json")
            prefix = origin/"prefix.json"
            family = key([e["move"] for e in read(prefix)[:12]])
            private = {k:v for k,v in read(history).items() if k in ("side","observations","ownMoves")}
            identity = key(private)
            if family in heldout or identity in seen:
                excluded["test opening" if family in heldout else "duplicate private history"]+=1
                continue
            if len(c["actions"])<2:
                excluded["one action"]+=1
                continue
            record,path = training_root(study,protocol,c,origin)
            if not record or record.get("error") or not record.get("roots") or record["move"] not in c["actions"]:
                excluded["missing eligible native comparison"]+=1
                continue
            state = PrivateState.restore(private)
            inputs,coverage = action_features(state,record["roots"],c["actions"],record["move"],engine)
            if inputs is None:
                excluded["no compatible roots"]+=1
                continue
            pay = defaultdict(dict)
            for j in jobs[c["index"]]:
                result_path = folder/f"branch-{j['index']:04d}"/"result.json"
                r = read(result_path)
                assert r["job"]==j and r["status"]=="complete" and r["result"] in ("1-0","0-1","1/2-1/2")
                a = c["actions"][j["action"]]
                assert j["repeat"] not in pay[a]
                pay[a][j["repeat"]] = .5 if r["result"]=="1/2-1/2" else float((r["result"]=="1-0")==state.side)
                pins[str(result_path.relative_to(ROOT))]=sha(result_path)
            assert set(pay)==set(c["actions"]) and len({tuple(sorted(v)) for v in pay.values()})==1
            seen.add(identity)
            for f in (path,history,prefix):
                pins[str(f.relative_to(ROOT))]=sha(f)
            rows.append(dict(study=study,id=c["id"],family=family,privateDigest=identity,coverage=coverage,
                             native=record["move"],features=inputs,terminalGames=sum(len(v) for v in pay.values()),
                             points={a:sum(v.values())/len(v) for a,v in pay.items()}))
    return rows, dict(excluded=dict(excluded),pins=pins)


def select(values,native):
    return min(values,key=lambda a:(-values[a], a!=native, a))


def study(path):
    plan=read(path)
    with compute_slot("train and seal private-set move values"):
        out=ROOT/plan["researchOutput"]
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",plan)
        for f,h in plan["hashes"].items():
            assert sha(ROOT/f)==h, f
        proposals=ROOT/plan["output"]
        assert read(proposals/"protocol.json")==plan
        cases=read(proposals/"cases.json")
        fixtures=[]
        excluded=set()
        for c in cases:
            spec=c["spec"]
            frames=read(ROOT/spec["directory"]/"replay.json")["frames"]
            if len(frames)>12:
                excluded.add(key([f["move"] for f in frames[1:13]]))
            fixtures.append((c,frames))
        engine=get_engine(plan)
        try:
            rows,training=train(plan,excluded,engine)
            assert len(rows)>=30 and not {r["family"] for r in rows}&excluded
            save(out/"training-inputs.json",training)
            save(out/"training-rows.json",rows)
            variants={"static":CONTROL,"belief":CONTROL+BELIEF,"history":CONTROL+BELIEF+HISTORY}
            models={k:estimate(rows,v) for k,v in variants.items()}
            save(out/"models.json",models)
            sealed={}
            for c,frames in fixtures:
                if c["status"]!="complete":
                    continue
                s=c["spec"]
                state=PrivateState.restore(private_input(frames,s["ply"],s["white"]))
                frozen=read(proposals/s["id"]/"private-plan.json")
                a=frozen["actions"]
                assert tuple(frozen["menu"])==state.menu and c["actions"]==a
                menu=sorted({a["native"],a["diverse"]})
                record=trace(ROOT/s["directory"]/"opponent.jsonl",s["ply"])
                assert record["move"]==a["native"]
                x,coverage=action_features(state,record["roots"],menu,a["native"],engine)
                assert coverage["roots"]==c["distinct"]
                if not sealed:
                    # Order and duplicated encodings of the same roots cannot affect the decision.
                    duplicate=list(reversed(record["roots"]))+record["roots"][:2]
                    again,cov=action_features(state,duplicate,list(reversed(menu)),a["native"],engine)
                    assert x==again and coverage==cov
                    for z in x.values():
                        assert 0<=z["kingExposed"]<=1 and 0<=z["hiddenKingAttack"]<=z["kingExposed"]+1e-12
                        assert abs(z["stockfishStd"]**2-z["explainedStockfishVariance"]-z["unexplainedStockfishVariance"])<1e-10
                predictions={k:scores(m,x) for k,m in models.items()}
                sealed[s["id"]]=dict(actions=a,scores=predictions,chosen={k:select(v,a["native"]) for k,v in predictions.items()},
                                    roots=coverage["roots"],panel=s["panel"],features=x)
            save(out/"sealed-private-predictions.json",sealed)
            counts={k:sum(r["chosen"][k]!=r["actions"]["native"] for r in sealed.values()) for k in variants}
            summary=dict(trainingOrigins=len(rows),trainingFamilies=len({r["family"] for r in rows}),trainingDefender="release",
                         trainingTerminalGames=sum(r["terminalGames"] for r in rows),trainingByStudy=dict(Counter(r["study"] for r in rows)),
                         eligible=len(sealed),panels=dict(Counter(r["panel"] for r in sealed.values())),
                         nonNativeSelections=counts,distinctMenu=sum(r["actions"]["native"]!=r["actions"]["diverse"] for r in sealed.values()),
                         historyVsBelief=sum(r["chosen"]["history"]!=r["chosen"]["belief"] for r in sealed.values()),
                         eligibleForProspectiveTest=len(sealed)>=24 and len({r["panel"] for r in sealed.values()})==2 and counts["history"]>=4,
                         modelHash=sha(out/"models.json"),forecastHash=sha(out/"sealed-private-predictions.json"),
                         implementation={str(f.relative_to(ROOT)):sha(f) for f in [Path(__file__).resolve(),ROOT/"research/private_set_ranker.py"]})
            save(out/"fit-review.json",summary)
            print(json.dumps(summary))
        finally:
            engine.close()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("plan",type=Path)
    study(parser.parse_args().plan)
