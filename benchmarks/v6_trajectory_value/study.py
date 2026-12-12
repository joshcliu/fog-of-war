"""Prospectively specified development comparison on archived V6 games and forks."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.leaf_learning.learned_world import WorldValue
from benchmarks.v6_paired_preference.model import samples
from benchmarks.v6_trajectory_value import model

HERE = Path(__file__).resolve().parent
R = ROOT / "results"
OUT = R / "local-v6-trajectory-value-2026-11-21-v1"
FORK = R / "sketch5-v6-forced-pairs-2026-11-20-v1"
LABELS = R / "local-v6-paired-opportunity-2026-11-21-development-v1.json"
CORPUS = [("phase-clock-50","fixtures.json",200),("belief-parallel-playing","match-fixtures.json",100),
          ("opponent-response","match-fixtures.json",100),("white-opening-replication","fixtures.json",100)]
TARGET = {"1-0":1., "0-1":-1., "1/2-1/2":0.}

def read(path):
    return json.loads(path.read_bytes())

def gz(path):
    return json.loads(gzip.decompress(path.read_bytes()))

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def save(name,value):
    with (OUT/name).open("x") as f:
        json.dump(value,f,indent=2,allow_nan=False)
        f.write("\n")

def opening(moves):
    return hashlib.sha256(" ".join(moves[:8]).encode()).hexdigest()

def views(board):
    return (referee.observation(board,True),referee.observation(board,False))

def collect_private_forks():
    records = {}
    for s in read(FORK/"protocol.json")["slots"]:
        if s["stage"] != "pilot" or s["opponent"] != "candidate":
            continue
        folder = FORK/"pilot"/s["id"]
        path = folder/"decision.json"
        if not path.exists():
            continue
        # The lab prefix is used solely to exclude its eight-ply opening from fitting.
        moves = [row["move"] for row in gz(folder/"prefix.json.gz")["trace"]]
        assert len(moves)>=8
        records[s["id"]] = dict(opening=opening(moves),side=s["side"],data=read(path),sha=digest(path))
    assert len(records)==30
    return records

def inventory():
    rows=[]
    for panel, fixtures, expected in CORPUS:
        study=R/f"sketch5-v6-{panel}-2026-11-21-v1"
        specs=read(study/fixtures)
        assert len(specs)==expected and len({s["id"] for s in specs})==expected
        assert (study/"summary.json").is_file() or (study/"match-summary.json").is_file()
        for spec in specs:
            base=study/"match"/spec["id"]
            game=gz(base/"replay.json.gz")
            moves=tuple(frame["move"] for frame in game["frames"][1:])
            assert game["timeControl"]==dict(baseSeconds=180,incrementSeconds=2)
            assert read(base/"spec.json")==spec
            row=dict(panel=panel,id=spec["id"],opening=opening(moves),seed=spec["seed"],
                     path=str((base/"replay.json.gz").relative_to(ROOT)),sha=digest(base/"replay.json.gz"),
                     movesHash=hashlib.sha256(" ".join(moves).encode()).hexdigest(),
                     failedSide=game.get("failedSide"),result=TARGET[game["result"]],length=len(moves))
            rows.append(row)
    return rows

def extract(row, geometry):
    game=gz(ROOT/row["path"])
    board=referee.FowBoard()
    reps=Counter([referee.position_key(board)])
    data=[]
    before=views(board)
    frames=game["frames"]
    assert before==(frames[0]["white"],frames[0]["black"])
    for idx,frame in enumerate(frames[1:],1):
        assert referee.outcome(board,reps) is None
        board.push(board.parse_uci(frame["move"]))
        reps[referee.position_key(board)] += 1
        after=views(board)
        assert after==(frame["white"],frame["black"])
        assert "".join(board.piece_at(i).symbol() if board.piece_at(i) else "-" for i in range(64))==frame["board"]
        if idx < len(frames)-1 or referee.outcome(board,reps) is None:
            x=model.transition(geometry,board,before,after)
            data.append(x)
        before=after
    if game.get("failedSide"):
        assert game["result"]==("0-1" if game["failedSide"]=="white" else "1-0")
    else:
        assert referee.outcome(board,reps)==(game["result"],game["reason"])
    assert data
    return dict(x=np.asarray(data),opening=row["opening"],result=row["result"])

def inspect_fork(case,geometry,weights):
    d=case["data"]
    a,b=(d["row"][k] for k in ("move","pairAlternative"))
    selected,_=samples(d["weightedSearchRoots"])
    totals={k:[0.,0.] for k in ("material","direct","temporal")}
    rows=[]; locations=[]; terminals=0
    for fen,mass in selected:
        board=referee.FowBoard(fen)
        side=board.turn
        assert side==(case["side"]==0) and referee.outcome(board,Counter()) is None
        before=views(board)
        for j,action in enumerate((a,b)):
            child=board.copy(stack=False)
            child.push(child.parse_uci(action))
            value=referee.outcome(child,Counter())
            signed_mass=mass*(1 if side else -1)
            if value:
                terminals+=1
                for pair in totals.values():
                    pair[j]+=signed_mass*TARGET[value[0]]
                continue
            rows.append(model.transition(geometry,child,before,views(child)))
            locations.append((j,signed_mass))
    if rows:
        for k,values in model.predictions(np.asarray(rows),weights).items():
            for (j,mass),v in zip(locations,values):
                totals[k][j]+=mass*float(v)
    scored={k:[(1+v)/2 for v in vals] for k,vals in totals.items()}
    assert all(-1e-9<=v<=1+1e-9 for vals in scored.values() for v in vals)
    return dict(focalWhite=case["side"]==0,a=a,b=b,roots=len(selected),terminalChildren=terminals,
                probabilities=scored,chooseB={k:vals[1]-vals[0]>.03 for k,vals in scored.items()})

def groupmean(grouped):
    return float(np.mean([np.mean(items) for items in grouped.values()]))

def grade(forecasts,forks):
    labels=read(LABELS)
    assert labels["protocol"]==digest(FORK/"protocol.json")
    actual={c["id"]:c for c in labels["cases"] if c["opponent"]=="candidate"}
    assert actual.keys()==forecasts.keys()
    gains=defaultdict(list)
    scores={k:defaultdict(list) for k in ("native","material","direct","temporal")}
    changes={k:set() for k in scores if k!="native"}
    details=[]
    for key,case in actual.items():
        family=case["opening"]
        assert family==forks[key]["opening"] and len(case["samples"])==4
        a,b=map(float,np.mean(case["samples"],axis=0))
        decision=forecasts[key]["chooseB"]
        scores["native"][family].append(a)
        for k,switch in decision.items():
            scores[k][family].append(b if switch else a)
            if switch: changes[k].add(family)
        gains[family].append((b-a)*decision["temporal"])
        details.append(dict(id=key,aPoints=a,bPoints=b,temporalMove=forecasts[key]["b" if decision["temporal"] else "a"],
                            temporalGain=(b-a)*decision["temporal"],failedBranches=case["failed"]))
    v=np.asarray([np.mean(t) for t in gains.values()])
    boot=np.random.default_rng(2349018).choice(v,size=(10000,len(v))).mean(axis=1)
    return dict(returns={k:groupmean(d) for k,d in scores.items()},switched={k:len(d) for k,d in changes.items()},
                gain=float(v.mean()),interval95=np.quantile(boot,[.025,.975]).tolist(),
                details=details,failedBranches=sum(r["failedBranches"] for r in details))

def main():
    OUT.mkdir(exist_ok=False)
    model.contract()
    source=ROOT/"benchmarks/leaf_learning/world_value.cpp"
    binary=OUT/"world_value.so"
    subprocess.run(["c++","-O3","-std=c++17","-shared","-fPIC",str(source),"-o",str(binary)],check=True)
    geometry=WorldValue(binary)
    start=referee.FowBoard()
    pre=views(start)
    start.push(start.parse_uci("e2e4"))
    mirror=referee.FowBoard()
    mirror.turn=False
    mirror_pre=views(mirror)
    mirror.push(mirror.parse_uci("e7e5"))
    np.testing.assert_allclose(model.transition(geometry,start,pre,views(start)),
                               -model.transition(geometry,mirror,mirror_pre,views(mirror)))
    forks=collect_private_forks()
    data=inventory()
    test=[r for r in data if r["panel"]==CORPUS[-1][0]]
    forbidden={r["opening"] for r in test}|{c["opening"] for c in forks.values()}
    train=[];excluded=Counter();seen=set()
    for row in data:
        if row["panel"]==CORPUS[-1][0]:
            continue
        if row["opening"] in forbidden:
            excluded["held-out opening"]+=1
        elif row["movesHash"] in seen:
            excluded["duplicate moves"]+=1
        else:
            seen.add(row["movesHash"])
            train.append(row)
    save("inputs.json",dict(training=train,excluded=dict(excluded),test=test,
          privateForks={k:c["sha"] for k,c in forks.items()},
          sources={str(f.relative_to(ROOT)):digest(f) for f in (source,binary,HERE/"model.py",Path(__file__),
              HERE/"design.md",ROOT/"benchmarks/leaf_learning/learned_world.py",
              ROOT/"benchmarks/v6_paired_preference/model.py",ROOT/"vendor/mit-starter/referee.py")}))
    print(f"Fitting on {len(train)} games, holding out {len(test)} and {len(forks)} paired decisions",flush=True)
    training=[extract(g,geometry) for g in train]
    weights=model.fit(training)
    np.savez(OUT/"frozen.npz",**weights)
    weights=dict(np.load(OUT/"frozen.npz"))
    forecasts={k:inspect_fork(c,geometry,weights) for k,c in forks.items()}
    save("sealed-choices.json",forecasts)
    errors=defaultdict(lambda:defaultdict(list))
    for report in test:
        g=extract(report,geometry)
        for k,values in model.predictions(g["x"],weights).items():
            errors[k][g["opening"]].append(float(np.mean(((values-g["result"])/2)**2)))
    brier={k:groupmean(d) for k,d in errors.items()}
    fork_grade=grade(forecasts,forks)
    passed=(brier["temporal"]<brier["material"] and fork_grade["switched"]["temporal"]>=6
            and fork_grade["gain"]>=.03 and fork_grade["returns"]["temporal"]>fork_grade["returns"]["direct"])
    save("fork-grades.json",fork_grade.pop("details"))
    out=dict(trainingGames=len(train),trainingOpenings=len({g["opening"] for g in train}),
             trainingPositions=sum(len(g["x"]) for g in training),excluded=dict(excluded),testGames=len(test),
             testOpenings=len(errors["temporal"]),brier=brier,forks=len(forecasts),branchLabels=8*len(forecasts),
             trainingForfeits=sum(bool(r["failedSide"]) for r in train),testForfeits=sum(bool(r["failedSide"]) for r in test),
             grade=fork_grade,developmentPassed=bool(passed),strengthGames=0,modelHash=digest(OUT/"frozen.npz"),
             forecastsHash=digest(OUT/"sealed-choices.json"))
    save("summary.json",out)
    print(json.dumps(out),flush=True)

if __name__=="__main__":
    with compute_slot("V6 temporal-difference transition-value study"):
        main()

