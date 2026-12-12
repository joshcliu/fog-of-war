"""Fit a private, action-conditioned attack map and test it on entirely separate arena games."""
from collections import Counter
from pathlib import Path
from time import monotonic
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
from referee import FowBoard, fow_moves, observation
from research.private_attack_map import AttackMap, orient,project
from benchmarks.branch_iteration.elite_precedent_study import digest, opening
from benchmarks.continuation_value.worker_v3 import restore_referee
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_portfolio.review_fidelity import reference
from benchmarks.public_prior.features import prefix
from benchmarks.public_prior.inference import Prior
from benchmarks.submission_composition.study import read,save,sha

ARMS=("geometry","memory","visible")

def split(plan,parent):
    directory=ROOT/parent["collection"]
    manifest=read(directory/"manifest.json")
    catalog=read(directory/"plan.json")
    teams={r["id"]:r for r in catalog["teams"]}
    assert manifest["bothTop20"] and manifest["activeVersionsOnly"] and sha(directory/"plan.json")==manifest["planSha256"]
    excluded=set(read(ROOT/parent["output"]/"selection.json")["excludedFamilies"])
    prior=set()
    for r in read(ROOT/parent["oldInventory"])["games"]:
        if r["teachers"] and r["plies"]>=12:
            prior.add(opening(read(ROOT/r["path"])))
    candidates=[]
    for g in manifest["games"]:
        if g["plies"]<=13: continue
        sides=[s for s in ("white","black") if teams[g[s+"PlayerId"]]["rank"]<=5]
        if not sides: continue
        assert all(teams[g[s+"PlayerId"]]["rank"]<=20 and g[s+"Version"]==teams[g[s+"PlayerId"]]["activeVersion"] for s in ("white","black"))
        side=min(sides,key=lambda s:digest(plan["seed"],g["id"],s))
        file=ROOT/g["path"]
        assert sha(file)==g["sha256"]
        replay=read(file)
        assert replay["timeControl"]==dict(baseSeconds=180.,incrementSeconds=2.) and len(replay["frames"])-1==g["plies"]
        family=opening(replay)
        if family in excluded:continue
        seat=int(side=="black")
        plies=list(range(12+seat,min(96,g["plies"]),2))
        assert plies
        ply=min(plies,key=lambda t:digest(plan["seed"],g["id"],t))
        candidates.append(dict(game=g["id"],family=family,side=side,ply=ply,path=g["path"],sha256=g["sha256"]))
    candidates.sort(key=lambda g:digest(plan["seed"],g["game"]))
    used=set()
    panels={"test":[],"train":[]}
    for name,n in (("test",plan["testingFamilies"]),("train",plan["trainingFamilies"])):
        for g in candidates:
            if g["family"] in used or (name=="test" and g["family"] in prior): continue
            panels[name].append(g)
            used.add(g["family"])
            if len(panels[name])==n:break
        if len(panels[name])!=n:
            raise ValueError(f"Too few distinct families for {name}")
    return panels

def prepared(spec,seed):
    replay=read(ROOT/spec["path"]);ply=spec["ply"];side=spec["side"]
    board,reps,_=restore_referee(replay,ply)
    f=prefix(replay,side,ply)["features"]
    assert board.turn==(side=="white") and sorted(m.uci() for m in fow_moves(board))==f["legal"]
    action=min(f["legal"],key=lambda a:digest(seed,spec["game"],ply,a))
    return board,reps,f,action

def actual(board,move):
    b=board.copy(stack=False)
    b.push_uci(move)
    white=board.turn
    flip=0 if white else 56
    truth="".join(b.piece_at(sq).symbol() if b.piece_at(sq) else "-" for sq in range(64))
    attacked=[int(b.is_attacked_by(not white,sq^flip)) for sq in range(64)]
    return orient(truth,white),attacked

def test(model,spec,weights,seed):
    board,reps,f,a=prepared(spec,seed)
    after=project(f,a)
    truth,ys=actual(board,a)
    loss=np.zeros(3)
    certain=0
    for sq,y in enumerate(ys):
        prob,certified=model.probabilities(after,sq)
        if certified:
            assert prob==(float(y),)*3
            certain+=1
        loss+=(np.array(prob)-y)**2
    prior=dict(zip(f["legal"],map(float,reference(f,weights)),strict=True))
    start=monotonic()
    danger={}
    for m in f["legal"]:
        post=project(f,m)
        danger[m]=model.probabilities(post,post[0].index("K"))[0]
    elapsed=monotonic()-start
    choices={"prior":max(prior,key=prior.get)}
    for j,arm in enumerate(ARMS):
        choices[arm]=max(prior,key=lambda m:prior[m]*(1.-danger[m][j]))
    # Only now consult where the opponent can actually capture after each candidate.
    real={}
    for m in f["legal"]:
        b=board.copy(stack=False);b.push_uci(m)
        real[m]=int(b.is_attacked_by(not board.turn,b.king(board.turn)))
    kingloss={arm:sum((danger[m][j]-real[m])**2 for m in prior)/len(prior) for j,arm in enumerate(ARMS)}
    return dict(game=spec["game"],side=spec["side"],ply=spec["ply"],move=a,mapBrier=dict(zip(ARMS,loss/64,strict=True)),
                known=certain,kingBrier=kingloss,choices=choices,selectedKingLoss={arm:real[m] for arm,m in choices.items()},
                menuSize=len(prior),seconds=elapsed,kingForecast={arm:sum(d[j] for d in danger.values())/len(prior) for j,arm in enumerate(ARMS)},
                kingFrequency=sum(real.values())/len(real))

def fixture():
    for white in (True,False):
        for fen,action in [
             ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1","e1g1"),
             ("7k/8/8/3pP3/8/8/8/K7 w - d6 0 1","e5d6"),
             ("8/P6k/8/8/8/8/8/7K w - - 0 1","a7a8q")]:
            b=FowBoard(fen)
            if not white:
                b=FowBoard(b.mirror().fen(en_passant="fen"))
                action=action[0]+str(9-int(action[1]))+action[2]+str(9-int(action[3]))+action[4:]
            text="".join(b.piece_at(sq).symbol() if b.piece_at(sq) else "-" for sq in range(64))
            f=dict(view=text,memory=text,ages=[0]*64,side="white" if white else "black",ep=b.ep_square)
            post=project(f,action)
            truth,ys=actual(b,action)
            assert post[0]==truth
            for sq,y in enumerate(ys):
                p,known=AttackMap().probabilities(post,sq)
                assert known and p==(float(y),)*3

def main(path):
    p=read(path);parent=read(ROOT/p["parent"]);out=ROOT/p["output"]
    out.mkdir(exist_ok=False);save(out/"protocol.json",p)
    fixture()
    cases=split(p,parent);save(out/"split.json",cases)
    files=[path,Path(__file__),ROOT/"research/private_attack_map.py",ROOT/p["parent"],ROOT/parent["prior"],ROOT/parent["oldInventory"],
           ROOT/parent["collection"]/"manifest.json",ROOT/parent["output"]/"selection.json",ROOT/"benchmarks/branch_iteration/elite_precedent_study.py",
           ROOT/"benchmarks/public_prior/features.py",ROOT/"benchmarks/opponent_portfolio/review_fidelity.py",ROOT/"vendor/mit-starter/referee.py"]
    save(out/"pins.json",{str(f.relative_to(ROOT)):sha(f) for f in files})
    model=AttackMap()
    for g in cases["train"]:
        board,_,f,action=prepared(g,p["seed"])
        after=project(f,action);truth,ys=actual(board,action)
        for sq,y in enumerate(ys): assert model.train(after,sq,truth)==bool(y)
    model.dump(out/"checkpoint.json")
    model=AttackMap.load(out/"checkpoint.json")
    weights={k:v.astype(np.float64) for k,v in Prior(ROOT/parent["prior"]).weights.items()}
    rows=[test(model,g,weights,p["seed"]) for g in cases["test"]]
    save(out/"cases.json",rows)
    metrics={k:{a:float(np.mean([r[k][a] for r in rows])) for a in ARMS}
             for k in ("mapBrier","kingBrier","kingForecast")}
    gains=[r["mapBrier"]["geometry"]-r["mapBrier"]["memory"] for r in rows]
    rng=random.Random(p["seed"])
    samples=sorted(sum(rng.choices(gains,k=len(gains)))/len(gains) for _ in range(10000))
    losses={a:sum(r["selectedKingLoss"][a] for r in rows) for a in ("prior",*ARMS)}
    changes={a:sum(r["choices"][a]!=r["choices"]["prior"] for r in rows) for a in ARMS}
    passed=(samples[249]>0 and metrics["kingBrier"]["memory"]<=metrics["kingBrier"]["geometry"] and
            changes["memory"]>=4 and losses["memory"]<losses["prior"])
    result=dict(trainingPositions=len(cases["train"]),testingPositions=len(rows),checkpoint=sha(out/"checkpoint.json"),
                meanTurnBalanced=metrics,meanKingFrequency=float(np.mean([r["kingFrequency"] for r in rows])),
                paired95MapBrierGain=[samples[249],samples[9749]],immediateLoss=losses,changes=changes,
                testKingActions=sum(r["menuSize"] for r in rows),verifiedDeterministicSquares=sum(r["known"] for r in rows),
                medianSeconds=float(np.median([r["seconds"] for r in rows])),qualified=passed)
    save(out/"review.json",result);print(json.dumps(result))

if __name__=="__main__":
    import json
    with compute_slot("learn private attack maps"):
        main(Path(sys.argv[1]).resolve())
