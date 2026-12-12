"""Can private continuation values learned from ordinary games improve paired move labels?"""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

from benchmarks.v7_target_points.analyze import outcomes, score
from benchmarks.v7_target_response.policy import features


ROOT = Path(__file__).resolve().parents[2]
ID = "local-v7-archive-point-teacher-2026-11-27-v1"
PLAN = ROOT/"benchmarks/plans"/(ID+".json")
PARENT = "benchmarks/plans/sketch5-v7-target-response-forks-2026-11-27-v1.json"
NEW = "benchmarks/plans/sketch5-v7-points-override-600-2026-11-27-v1.json"
CORPUS = "data/quality-games-2026-11-23/local-v4plus.jsonl.gz"
PIECES = "PNBRQKpnbrqk"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def register():
    files = [Path(__file__), ROOT/PARENT,ROOT/NEW,ROOT/CORPUS,ROOT/"benchmarks/v7_target_points/analyze.py",
             ROOT/"benchmarks/v7_target_response/policy.py"]
    plan = dict(id=ID,at=datetime.now(timezone.utc).isoformat(),inputs={str(f.resolve().relative_to(ROOT)):digest(f) for f in files},
                source=json.loads((ROOT/PARENT).read_bytes())["output"],
                objective="Use archived private positions to reduce noise in paired terminal rewards. Change only the training label. Keep the 16-feature decision rule, penalty, proposal and strict positive threshold.",
                archive="Use non-forfeited, non-forked verified v4+ simulated games. Exclude all 64 original collector and 100 new whole-game opening families by first move pair. Keep a deterministic fifth of remaining families for critic validation. Pick one opening-stage turn per seat per archived game using its digest. Use a position four plies later if still playing. Each input contains only the acting seat's current view and last four private sight transitions. Predict terminal points. Weight each training family equally. Fit a regularized linear critic with fixed penalty 64, and compare it with a color and turn baseline.",
                moveTest="Leave out each of the 48 original development families in turn. Fit the original ridge rule on the other families using terminal point differences, and a new ridge rule on a 50/50 blend of terminal point difference and predicted four-ply continuation value difference. A branch already terminal by four plies uses its realized points for both terms. Both rules see exactly the same seven feature differences plus color terms at decision time. Grade only actual terminal points in excluded folds. Skip missing fork decisions for absolute totals and count zero gain per scheduled start.",
                gate="Advance to a fresh independent test if the teacher beats color/turn on held-out archive families and the lower endpoint of the opening-paired 95% interval for the new rule over original ridge exceeds zero. Report mean, intervals, switches and WDL even on a miss. Use no original 16 assessment or new match outcomes. Do not retune on the resulting labels.",
                mix=.5,criticPenalty=64.,movePenalty=4.,horizon=4,bootstrapSeed=3916509883)
    with PLAN.open("x") as f:
        json.dump(plan,f,indent=2)
        f.write("\n")


def key(line):
    return int.from_bytes(hashlib.sha256(" ".join(line).encode()).digest()[:8],"big")


def encode(frames, ply, side):
    """Keep the interface private, including only observations actually received by this seat."""
    seat = ("white","black")[side]
    views = [f[seat] for f in frames[max(0,ply-4):ply+1]]
    if side:
        views = [v.swapcase() for v in views]
    current = views[-1]
    assert len(current)==64
    x = np.zeros(4+8*18)
    x[:4] = [1., float(side==0), (ply//2+1)/20., current.count("?")/64.]
    for sq, piece in enumerate(current):
        rank = 7-sq//8 if side else sq//8
        region = 2*(rank//2)+int(sq%8>=4)
        if piece in PIECES:
            x[4+8*PIECES.index(piece)+region] += 1
        if piece=="?":
            for age,view in enumerate(reversed(views[:-1]),1):
                seen = view[sq]
                if seen!="?":
                    if seen in "pnbrqk":
                        x[4+8*(12+"pnbrqk".index(seen))+region] += 1/age
                    break
    return x


def ridge(x,y,penalty, weights=None):
    scale = np.ones(len(x)) if weights is None else weights
    return np.linalg.solve(x.T @ (scale[:,None]*x)+penalty*np.eye(x.shape[1]), x.T @ (scale*y))


def archive(plan, exclude):
    counts = Counter()
    xs, ys, families = [], [], []
    with gzip.open(ROOT/CORPUS,"rt") as f:
        for line in f:
            game=json.loads(line)
            counts["scanned"]+=1
            family=tuple(game["moves"][:2])
            if game["failedSide"] or game["forkOrigin"] is not None or len(family)<2 or family in exclude:
                continue
            assert all(s["releaseLineageAtLeast"]>=4 for s in game["players"].values())
            used=False
            for side in (0,1):
                turn=(5,9,13,17)[int(game["key"][2*side:2*side+2],16)%4]
                ply=2*(turn-1)+side+plan["horizon"]
                if ply>=len(game["moves"]):
                    continue
                xs.append(encode(game["frames"],ply,side))
                ys.append(score(game["result"],side))
                families.append(family)
                used=True
            if used:
                counts["games"]+=1
    x,y=np.stack(xs),np.array(ys)
    test=np.array([key(f)%5==0 for f in families])
    assert set(f for i,f in enumerate(families) if test[i]).isdisjoint(f for i,f in enumerate(families) if not test[i])
    freq=Counter(f for i,f in enumerate(families) if not test[i])
    weights=np.array([1./freq[f] for i,f in enumerate(families) if not test[i]])
    weights*=len(weights)/weights.sum()
    predictions={}
    for name, cols in (("colorTurn",3),("privateValue",x.shape[1])):
        coef=ridge(x[~test,:cols],y[~test],plan["criticPenalty"],weights)
        predictions[name]=np.clip(x[test,:cols]@coef,0,1)
    family_errors=defaultdict(list)
    for f, pred_small, pred_full, target in zip((f for i,f in enumerate(families) if test[i]),
            predictions["colorTurn"],predictions["privateValue"],y[test],strict=True):
        family_errors[f].append([(pred_small-target)**2,(pred_full-target)**2])
    mses=np.mean([np.mean(values,axis=0) for values in family_errors.values()],axis=0)
    return coef, dict(counts,trainDecisions=int(sum(~test)),validationDecisions=int(sum(test)),
                      trainingFamilies=len(freq),validationFamilies=len(family_errors),colorTurnMSE=mses[0],privateMSE=mses[1])


def evaluate(plan, coef, assignments):
    path=ROOT/plan["source"]
    samples=[]
    for s in assignments:
        if s["split"]!="development":
            continue
        folder=path/"forks"/str(s["index"])
        r=json.loads((folder/"receipt.json").read_bytes())
        assert all(r[k]==s[k] for k in ("split","turn","block","side","index"))
        if not r["enrolled"]:
            continue
        side=r["side"]
        origin=2*(r["turn"]-1)+side
        pairs=outcomes(r)
        priors=[]
        for rep,pair in enumerate(pairs):
            predicted=[]
            for arm,target in zip(("native","alternative"),pair,strict=True):
                with gzip.open(folder/f"{arm}-{rep}.json.gz","rt") as stream:
                    g=json.load(stream)
                assert score(g["outcome"]["result"],side)==target and g["frames"][origin+1]["move"]==r[arm]
                horizon=origin+plan["horizon"]
                predicted.append(target if horizon>=len(g["frames"])-1 else
                                 float(np.clip(encode(g["frames"],horizon,side)@coef,0,1)))
            priors.append(predicted[1]-predicted[0])
        terminal=np.mean([a-n for n,a in pairs])
        blended=(1-plan["mix"])*terminal+plan["mix"]*np.mean(priors)
        samples.append((r,features(r),pairs,terminal,blended))
    assert len(samples)==95
    blocks=sorted({s["block"] for s in assignments if s["split"]=="development"})
    record={arm:Counter() for arm in ("native","ridge","teacher")}
    gains=[]; decisions=[]; counts=Counter()
    for block in blocks:
        fit=[s for s in samples if s[0]["block"]!=block]
        x=np.stack([s[1] for s in fit])
        coefs={name:ridge(x,np.array([s[col] for s in fit]),plan["movePenalty"]) for name,col in (("ridge",3),("teacher",4))}
        total=0.
        for row,vec,pairs,_,_ in samples:
            if row["block"]!=block:
                continue
            picks={"native":False,**{arm:bool(vec@c>0) for arm,c in coefs.items()}}
            for arm,switch in picks.items():
                counts[arm]+=int(switch)
                for pair in pairs:
                    record[arm][pair[int(switch)]]+=1
            total+=sum(pair[int(picks["teacher"])]-pair[int(picks["ridge"])] for pair in pairs)
            decisions.append(dict(index=row["index"],block=block,picks=picks))
        gains.append(total/4.)  # two seats and two continuations per scheduled family
    boot=np.random.default_rng(plan["bootstrapSeed"]).choice(gains,size=(10000,len(blocks))).mean(axis=1)
    return dict(arms={name:dict(wins=c[1.],draws=c[.5],losses=c[0.],points=c[1.]+.5*c[.5],switches=counts[name])
                       for name,c in record.items()},developmentFamilies=len(blocks),eligible=len(samples),
                teacherMinusRidge=np.mean(gains),paired95=np.quantile(boot,[.025,.975]).tolist(),decisions=decisions)


def main():
    plan=json.loads(PLAN.read_bytes())
    assert all(digest(ROOT/f)==h for f,h in plan["inputs"].items())
    p=json.loads((ROOT/PARENT).read_bytes())
    exclude={tuple(s["opening"][:2]) for s in p["origins"]}
    exclude.update(tuple(line[:2]) for line in json.loads((ROOT/NEW).read_bytes())["openings"])
    assert len(exclude)==164
    coef,validation=archive(plan,exclude)
    result=evaluate(plan,coef,p["origins"])
    result.update(archive=validation,qualified=bool(validation["privateMSE"]<validation["colorTurnMSE"] and result["paired95"][0]>0),
                  protocolSha=digest(PLAN))
    out=ROOT/"results"/ID
    out.mkdir(exist_ok=False)
    (out/"result.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    (out/"critic.json").write_text(json.dumps(dict(coef=coef.tolist(),protocolSha=digest(PLAN)))+"\n")
    print(json.dumps({k:v for k,v in result.items() if k!="decisions"},indent=2))


if __name__=="__main__":
    if sys.argv[1:]==["register"]:
        register()
    else:
        main()
