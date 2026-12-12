"""Find tied defenses in private transcripts, freeze them, then score paired counterfactuals."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from statistics import mean, median
import ctypes as C
import json
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard, fow_moves, observation, outcome, position_key
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.search_value_checkpoint.study import metrics
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.threat_reply.private_priority import model, PLAN, LIB

HERE = Path(__file__).resolve().parent
DESIGN = HERE/"design.json"
OUT = ROOT/"results"/read(DESIGN)["id"]
ARMS = ("native","scan","horizon")
TEXT = C.c_char_p
INT = C.c_int
DOUBLE = C.c_double


def strings(values):
    return (TEXT*len(values))(*(v.encode() for v in values))


@lru_cache(maxsize=1)
def library():
    lib = C.CDLL(str(OUT/"survival.so"))
    lib.root_losses.argtypes = [C.POINTER(TEXT),C.POINTER(INT),INT,TEXT,INT,C.POINTER(TEXT),INT,C.POINTER(INT),C.POINTER(INT)]
    lib.fit_defense.argtypes = [C.POINTER(TEXT),C.POINTER(INT),INT,INT,TEXT,C.POINTER(DOUBLE),C.POINTER(DOUBLE),TEXT,C.POINTER(DOUBLE)]
    return lib


def arrays(roots):
    return strings(roots), (INT*len(roots))(*roots.values()), len(roots)


def immediate(roots, view, white, menu):
    accepted = (INT*len(roots))()
    losses = (INT*len(menu))()
    result = library().root_losses(*arrays(roots),view.encode(),white,strings(menu),len(menu),accepted,losses)
    if result != 1:
        raise ValueError(f"root eligibility failed {result}")
    return {f:n for (f,n),ok in zip(roots.items(),accepted) if ok},dict(zip(menu,losses))


def fit(roots, white, uci, test=None):
    data = (DOUBLE*10)()
    head = model()
    code = library().fit_defense(*arrays(roots),white,uci.encode(),head.logits,head.weights,test.encode() if test else b"",data)
    if code!=1:
        raise ValueError(f"forecast failed {uci} with {code}")
    return list(data)


def forecast(row, tracker):
    guard = row.get("kingGuard") or {}
    if row["source"]!="search" or not guard.get("completed") or not row.get("roots") or not guard.get("counts"):
        return None
    menu = tuple(sorted(m.uci() for m in tracker.legal_moves()))
    root_counts = Counter(row["roots"])
    roots, losses = immediate(root_counts,tracker.current,tracker.side,menu)
    native = row["move"]
    low = min(losses.values())
    if not roots or low==0 or losses[native]!=low:
        return None
    tied = [m for m in menu if losses[m]==low]
    counts,values = guard["counts"],guard.get("values") or {}
    n = guard["worlds"]
    if len(tied)<2 or n<=0 or any(m not in counts or counts[m][0]!=n or not 0<=counts[m][1]<=n for m in tied):
        return None
    order = lambda m:(-values.get(m,-2.),m)
    others = sorted(set(tied)-{native},key=lambda m:(counts[m][1],*order(m)))
    options = [native,*others[:3]]
    details = {}
    for m in options:
        direct, shared, oracle, groups = fit(roots,tracker.side,m)[:4]
        assert abs((1-direct)*sum(roots.values())-low)<1e-7
        first = 1-counts[m][1]/n
        value = first*(shared/direct) if direct>0 else 0.
        details[m] = dict(scan=first,horizon=value,rootSurvival=direct,shared=shared,oracle=oracle,
                          groups=int(groups),guardCount=counts[m][1],nativeValue=values.get(m))
    def pick(field):
        best = max(d[field] for d in details.values())
        return min((m for m in options if best-details[m][field] < 1e-10),key=lambda m:(m!=native,*order(m)))
    return dict(ply=row["ply"],native=native,scan=pick("scan"),horizon=pick("horizon"),rootLoss=low,
                draws=sum(roots.values()),guardWorlds=n,options=details,roots=roots,view=tracker.current)


def process_case(task):
    panel,folder,force = task
    root = ROOT/folder
    spec = read(root/"spec.json")
    side = spec["color"]
    tracker = ObservationTracker(side=="white")
    events = read(root/"replay.json")["protocol"]["events"]
    logs = {r["ply"]:r for r in metrics(root/"candidate.jsonl")}
    checked = 0
    for e in events:
        if e["side"] != side:
            continue
        msg = e["text"]
        if e["direction"]=="input" and len(msg)==64:
            tracker.observe(msg)
        if e["direction"]!="output" or not msg.startswith("move "):
            continue
        row = logs[e["ply"]]
        assert row["move"]==msg[5:]
        if row["ply"]>=8 and (force is None or row["ply"]==force):
            checked+=1
            result = forecast(row,tracker)
            if result:
                return dict(panel=panel,folder=folder,seed=spec["seed"],side=side,checked=checked,forecast=result)
        tracker.record_move(chess.Move.from_uci(row["move"]))
    return dict(panel=panel,folder=folder,seed=spec["seed"],side=side,checked=checked,forecast=None)


def score(case):
    f=case["forecast"]
    if f is None:
        return None
    frames=read(ROOT/case["folder"]/"replay.json")["frames"]
    board=FowBoard()
    reps=Counter({position_key(board):1})
    for frame in frames[1:f["ply"]+1]:
        board.push_uci(frame["move"])
        reps[position_key(board)]+=1
    white=case["side"]=="white"
    assert observation(board,white)==f["view"] and outcome(board,reps) is None
    assert board.turn==white and frames[f["ply"]+1]["move"]==f["native"]
    fen=board.fen(en_passant="fen",promoted=True)
    options={}
    for uci in f["options"]:
        assert chess.Move.from_uci(uci) in fow_moves(board)
        data=fit(f["roots"],white,uci,fen)
        assert np.allclose(data[:4],[f["options"][uci][v] for v in ("rootSurvival","shared","oracle","groups")],rtol=0,atol=1e-8)
        board.push_uci(uci)
        key=position_key(board)
        reps[key]+=1
        result=outcome(board,reps)
        reps[key]-=1
        board.pop()
        loss=result is not None and result[0]==("0-1" if white else "1-0")
        # The real prefix supplies first-action repetitions. Future modeled replies
        # lack path-specific repetition history, as declared in the protocol.
        if result:
            data[4:10]=[float(not loss),float(not loss),0.,0.,0.,0.]
        options[uci]=dict(immediate=float(not loss),model=data[4],uniform=data[5],seenModel=data[6],
                          seenUniform=data[7],liveModel=data[8],liveUniform=data[9],ending=result)
    return dict(panel=case["panel"],seed=case["seed"],side=case["side"],folder=case["folder"],ply=f["ply"],
                picks={a:f[a] for a in ARMS},options=options)


def aggregate(rows):
    scores={}
    for arm in ARMS:
        chosen=[r["options"][r["picks"][arm]] for r in rows]
        scores[arm]=dict(moved=sum(r["picks"][arm]!=r["picks"]["native"] for r in rows),
            **({m:mean([v[m] for v in chosen]) for m in ("immediate","model","uniform")} if chosen else {}))
        if chosen:
            den=sum(v["liveModel"] for v in chosen)
            scores[arm]["seenShareOfLive"]=sum(v["seenModel"] for v in chosen)/den if den else None
    return dict(cases=len(rows),scores=scores)


def paired(rows, arm, baseline):
    groups=defaultdict(list)
    for row in rows:
        opts=row["options"]
        groups[row["panel"],row["seed"]].append(opts[row["picks"][arm]]["model"]-opts[row["picks"][baseline]]["model"])
    if not groups:
        return None
    blocks=list(groups.values()); counts=np.array([len(x) for x in blocks]); sums=np.array([sum(x) for x in blocks])
    draw=np.random.default_rng(391117).integers(len(blocks),size=(20000,len(blocks)))
    interval=np.quantile(sums[draw].sum(1)/counts[draw].sum(1),[.025,.975])
    return dict(groups=len(groups),mean=float(sum(sums)/sum(counts)),paired95=interval.tolist())


def main():
    from benchmarks.tied_defense.verify import fixtures
    plan=read(DESIGN)
    with compute_slot(plan["id"]):
        OUT.mkdir(exist_ok=True)
        target=OUT/"survival.so"
        inputs=[HERE/"survival.cpp",ROOT/"benchmarks/contextual_search/reply_views.cpp",
                ROOT/"benchmarks/contextual_search/history.cpp",ROOT/"native/belief.cpp",
                Path(__file__),HERE/"verify.py",DESIGN,LIB,PLAN]
        trained=read(PLAN)
        inputs.extend(ROOT/trained[k] for k in ("lookup","head"))
        pins={str(p.relative_to(ROOT)):sha(p) for p in inputs}
        if not (OUT/"qualification.json").exists():
            subprocess.run(["c++","-std=c++17","-O3","-shared","-fPIC",str(HERE/"survival.cpp"),"-o",str(target)],check=True)
            tests=fixtures()
            save(OUT/"qualification.json",dict(hashes=pins,library=sha(target),fixtures=tests))
        else:
            old=read(OUT/"qualification.json")
            assert old["hashes"]==pins and sha(target)==old["library"]
        tasks=[]
        archives={}
        for panel,(name,arm) in plan["panels"].items():
            folder=ROOT/"results"/name
            assert (folder/"independent-review.json").is_file()
            protocol=read(folder/"protocol.json")
            for g in protocol["games"]:
                if g["stage"]=="population" and g["arm"]==arm:
                    dest=folder/arm/g["id"]/"game"
                    assert read(dest/"audit.json")["passed"]
                    for f in ("spec.json","replay.json","candidate.jsonl"):
                        archives[str((dest/f).relative_to(ROOT))]=sha(dest/f)
                    tasks.append((panel,str(dest.relative_to(ROOT)),None))
        demo="results/sketch5-threat-reply-2026-11-16-rc1/threat/threat-population-auxiliary-389714102-black/game"
        tasks.append(("example",demo,115))
        if not (OUT/"forecasts.json").exists():
            with ProcessPoolExecutor(max_workers=4) as pool:
                forecasts=list(pool.map(process_case,tasks))
            save(OUT/"forecasts.json",forecasts)
            save(OUT/"sealed.json",dict(forecasts=sha(OUT/"forecasts.json"),inputs=archives))
        seal=read(OUT/"sealed.json")
        assert sha(OUT/"forecasts.json")==seal["forecasts"] and seal["inputs"]==archives
        forecasts=read(OUT/"forecasts.json")
        with ProcessPoolExecutor(max_workers=4) as pool:
            scored=[r for r in pool.map(score,forecasts) if r]
        cells={p:aggregate([r for r in scored if r["panel"]==p]) for p in list(plan["panels"])+["example"]}
        transfer=[r for r in scored if r["panel"].startswith("transfer")]
        comparisons={}
        for arm,base in (("horizon","native"),("scan","native"),("horizon","scan")):
            interval=paired(transfer,arm,base)
            both=all(v["cases"] and all(v["scores"][arm][m]>v["scores"][base][m] for m in ("model","uniform"))
                     for k,v in cells.items() if k.startswith("transfer"))
            comparisons[arm+"-"+base]=dict(interval=interval,improvedBothPanelsAndModels=bool(both),
                passed=bool(both and interval and interval["paired95"][0]>0))
        result=dict(cells=cells,comparisons=comparisons,eligibleScan=comparisons["scan-native"]["passed"],
                    eligibleHorizon=(comparisons["horizon-native"]["passed"] and comparisons["horizon-scan"]["improvedBothPanelsAndModels"]),
                    gamesByPanel=dict(Counter(t[0] for t in tasks if t[0]!="example")),
                    sealed=seal["forecasts"],scored=scored)
        if (OUT/"review.json").exists():
            assert read(OUT/"review.json")==json.loads(json.dumps(result))
        else:
            save(OUT/"review.json",result)
        print(json.dumps({k:v for k,v in result.items() if k!="scored"}),flush=True)


if __name__=="__main__":
    main()
