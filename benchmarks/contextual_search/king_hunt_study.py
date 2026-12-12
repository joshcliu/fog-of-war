"""Forecast from private endpoints first, then score the sealed decisions with the official referee."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import ctypes as C
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard, fow_moves, observation
from benchmarks.contextual_search.king_hunt_policy import KingHunt, choose
from benchmarks.leaf_learning.closed_review import danger
from benchmarks.private_danger.predict import proposals
from benchmarks.submission_composition.study import read, save, sha

PLAN = ROOT/"benchmarks/plans/opponent-king-hunt-2026-11-17-v1.json"
P = read(PLAN)
OUT = ROOT/"results"/P["id"]
NAMES = ["native", "uniform", "generic", "fixedHunt", "adaptiveHunt"]


def forecast(folder):
    spec = read(folder/"spec.json")
    assert read(folder/"audit.json")["passed"] and spec["arm"]=="release"
    # This projection strips all opponent moves, terminal labels and true boards.
    views = [f[spec["color"]] for f in read(folder/"replay.json")["frames"]]
    trace = [json.loads(l) for l in (folder/"candidate.jsonl").read_text().splitlines()]
    predictor = KingHunt(OUT/"hunt.so", ROOT/P["odds"], ROOT/P["head"])
    rows = []
    parity_checks = witnessed_checks = 0
    for prev, now in zip(trace, trace[1:]):
        ply = now["ply"]
        assert prev["ply"]+2==ply
        args = (views[ply-2], prev["move"], views[ply-1], views[ply])
        options = proposals(now) if ply>=12 else []
        guard = now.get("kingGuard") or {}
        native = [guard["counts"][m][1]/guard["worlds"] for m in options]
        roots = prev["roots"]
        result = predictor.predict(roots, *args, options, native)
        if options:
            # Cross-check a single parent's path counts, both existing reply models
            # and action-specific capture masses against independent board pushes.
            if roots and parity_checks<5:
                fen = roots[0]
                if observation(FowBoard(fen),spec["color"]=="white")==args[0]:
                    children = predictor.model.children(fen,*args)
                    n = len(options)
                    stride = 1+2*n
                    sums = (C.c_double*(3*stride))()
                    encoded = (C.c_char_p*n)(*(m.encode() for m in options))
                    count = predictor.step(fen.encode(),*(s.encode() for s in args),predictor.model.logits,
                                           predictor.model.weights,encoded,n,sums)
                    assert count==len(children)
                    expected = np.zeros((2,stride))
                    for child,reply,generic,uniform in children:
                        board=FowBoard(child)
                        assert observation(board,board.turn)==views[ply]
                        menu=set(fow_moves(board))
                        for t,weight in enumerate((uniform,generic)):
                            expected[t,0]+=weight
                            for j,uci in enumerate(options):
                                move=chess.Move.from_uci(uci)
                                if move in menu:
                                    expected[t,1+j]+=weight
                                    expected[t,1+n+j]+=weight*danger(board,move,board.turn)
                    np.testing.assert_allclose(expected, np.asarray(sums)[:2*stride].reshape(2,stride),
                                               atol=1e-11,rtol=1e-10)
                    parity_checks+=1
                    witnessed_checks+=bool(children)
            rows.append(dict(ply=ply,actions=options,**result))
    path=OUT/(spec["id"]+".json")
    save(path,dict(spec=spec,rows=rows,parity=parity_checks,witnessedParity=witnessed_checks,
                   candidateTrace=sha(folder/"candidate.jsonl"), replay=sha(folder/"replay.json")))
    return spec["id"],sha(path)


def score(folder, digest):
    path=OUT/(read(folder/"spec.json")["id"]+".json")
    assert sha(path)==digest
    log=read(path)
    assert log["replay"]==sha(folder/"replay.json")
    frames=read(folder/"replay.json")["frames"]
    spec=log["spec"]
    b=FowBoard()
    by_ply={r["ply"]:r for r in log["rows"]}
    records=[]
    for frame in frames:
        if frame["ply"]:
            b.push_uci(frame["move"])
        row=by_ply.get(frame["ply"])
        if row is None:
            continue
        assert observation(b,b.turn)==frame[spec["color"]] and b.turn==(spec["color"]=="white")
        actions=[chess.Move.from_uci(m) for m in row["actions"]]
        assert set(actions)<=set(fow_moves(b))
        labels=np.array([danger(b,m,b.turn) for m in actions],dtype=int)
        risks=np.array(row["risks"])
        choices=[choose(r) for r in risks]
        records.append(dict(ply=row["ply"], positives=int(labels.sum()), actions=len(labels),
                            brier=((risks-labels)**2).mean(axis=1),
                            falsePos=((risks>=.1)&(labels==0)).sum(axis=1),
                            safe=int((labels==0).sum()), played=int(labels[0]),
                            exposed=labels[choices], choices=choices, labels=labels.tolist(), row=row))
    return spec,records,log["parity"],log["witnessedParity"]


def adjudicate(folders, pins):
    scores=[]
    empty=[]
    examples=[]
    counters=np.zeros(5,dtype=int)
    switches=np.zeros(5,dtype=int)
    played=positions=active=positives=actions=parity=witnessed=0
    ms=[];priors=[]
    for folder in folders:
        spec,records,checked,seen=score(folder,pins[folder.parent.name])
        parity+=checked
        witnessed+=seen
        if not records:
            empty.append(spec["id"])
            continue
        scores.append((spec,np.mean([r["brier"] for r in records],axis=0),
                       np.sum([r["falsePos"] for r in records],axis=0)/sum(r["safe"] for r in records)))
        for r in records:
            row=r["row"]
            positions+=1
            active+=int(row["parents"]>=8)
            ms.append(row["ms"])
            priors.append(row["prior"])
            positives+=r["positives"]
            actions+=r["actions"]
            played+=r["played"]
            counters+=r["exposed"]
            switches+=np.array(r["choices"])!=0
            if r["played"]!=r["exposed"][-1] or r["exposed"][2]!=r["exposed"][-1]:
                examples.append(dict(game=spec["id"],ply=r["ply"],moves=row["actions"],labels=r["labels"],
                                     estimates=row["risks"],selections=r["choices"],prior=row["prior"],
                                     parents=row["parents"]))
    paired={}
    for spec,errors,false in scores:
        paired.setdefault((spec["opponent"],spec["seed"]),[]).append((errors,false))
    assert len(paired)==24 and all(len(g) in (1,2) for g in paired.values())
    rng=np.random.default_rng(7171601)
    means={k:np.mean(g,axis=0) for k,g in paired.items() if len(g)==2}
    draws=[]
    for opp in sorted({k[0] for k in means}):
        a=np.stack([v for k,v in means.items() if k[0]==opp])
        assert len(a)>=10
        draws.append(a[rng.integers(len(a),size=(20000,len(a)))].mean(axis=1))
    boot=np.mean(draws,axis=0)
    err,false=np.mean(list(means.values()),axis=0)
    diff=np.quantile(boot[:,0,4]-boot[:,0,2],[.025,.975])
    criteria=dict(coverage=active>=positions/3,beatsNative=err[4]<err[0],beatsGeneric=err[4]<err[2],
                  upperBelowZero=diff[1]<0,falseAlarmCheck=false[4]<=false[2],
                  fewerExposures=counters[4]<played and counters[4]<=counters[2])
    assert witnessed>0
    return dict(games=len(folders),scorableGames=len(scores),emptyGames=empty,completeSeedPairs=len(means),positions=positions,active=active,
                actions=actions,exposedOptions=positives,safeOptions=actions-positives,
                controls=NAMES,brier=err.tolist(),falsePositiveRate=false.tolist(),
                adaptiveMinusGeneric95=diff.tolist(),recordedMoveExposures=played,
                ruleExposures=counters.tolist(),ruleSwitches=switches.tolist(),
                millisecondsP50P95=np.quantile(ms,[.5,.95]).tolist(),priorP10P50P90=np.quantile(priors,[.1,.5,.9]).tolist(),
                parentChecks=parity,checksWithSurvivors=witnessed,criteria={k:bool(v) for k,v in criteria.items()},
                passed=bool(all(criteria.values())),examples=examples)


def main():
    out=OUT
    folders=sorted((ROOT/P["panel"]).glob("release-population-*/game"))
    assert len(folders)==48 and all(sha(ROOT/P[k])==P[k+"Sha256"] for k in ("odds","head"))
    out.mkdir(exist_ok=False)
    here=Path(__file__).parent
    inputs=[PLAN,Path(__file__),here/"king_hunt.cpp",here/"king_hunt_policy.py",here/"history.cpp",
            here/"kernel.py",ROOT/"native/belief.cpp",ROOT/P["odds"],ROOT/P["head"],ROOT/"vendor/mit-starter/referee.py",
            ROOT/"benchmarks/private_danger/predict.py",ROOT/"benchmarks/leaf_learning/closed_review.py"]
    save(out/"pins.json",{str(p.relative_to(ROOT)):sha(p) for p in inputs})
    subprocess.run(["c++","-std=c++17","-O3","-dynamiclib",str(here/"king_hunt.cpp"),"-o",str(out/"hunt.so")],check=True)
    with ProcessPoolExecutor(max_workers=4) as workers:
        pins=dict(workers.map(forecast,folders))
    save(out/"sealed.json",dict(games=pins,protocol=sha(PLAN),native=sha(out/"hunt.so")))
    report=adjudicate(folders,read(out/"sealed.json")["games"])
    save(out/"review.json",report)
    print(json.dumps({k:v for k,v in report.items() if k!="examples"}),flush=True)


if __name__=="__main__":
    if sys.argv[1:]==["--score-sealed"]:
        sealed=read(OUT/"sealed.json")
        assert sealed["protocol"]==sha(PLAN) and sealed["native"]==sha(OUT/"hunt.so")
        folders=sorted((ROOT/P["panel"]).glob("release-population-*/game"))
        assert {g.parent.name for g in folders}==set(sealed["games"])
        result=adjudicate(folders,sealed["games"])
        result["scorerSha256"]=sha(Path(__file__))
        save(OUT/"review.json",result)
        print(json.dumps({k:v for k,v in result.items() if k!="examples"}))
    else:
        main()
