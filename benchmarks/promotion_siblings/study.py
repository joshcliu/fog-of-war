"""Evaluate hidden back-rank piece probabilities on all activated private decision histories."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import json
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard,observation,position_key
from benchmarks.promotion_siblings.policy import world,weights,TYPES
from benchmarks.private_danger.predict import proposals
from benchmarks.checkpoint_rollouts.escape_support import exposed
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import sha,save,read

DESIGN=ROOT/"benchmarks/plans/promotion-sibling-diagnostic-rc1.json"


def probabilities(pieces, ws):
    p=Counter()
    for x,w in zip(pieces,ws,strict=True):
        p[x]+=w
    return np.array([p[c]/sum(ws) for c in TYPES+"-"])


def inspect(job):
    study,s,prior=job
    folder=ROOT/"results"/study/s["id"]/"game"
    assert read(folder/"audit.json")["passed"] and read(folder/"summary.json")["failure"] is None
    rows={r["ply"]:r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())}
    frames=read(folder/"replay.json")["frames"]
    b=FowBoard()
    white=s["color"]=="white"
    found=[]
    for f,nxt in zip(frames,frames[1:]):
        r=rows.get(f["ply"])
        if r and r["source"]=="search" and len(r["roots"])>=4:
            view=f[s["color"]]
            assert r["move"]==nxt["move"] and b.turn==white and view==observation(b,white)
            states=[world(fen) for fen in r["roots"]]
            w,squares=weights(states,TYPES,prior,white,view)
            if squares:
                native=[1.]*len(w)
                moves=proposals(r)
                private_boards=[FowBoard(fen) for fen in r["roots"]]
                proposals_delta=[]
                for m in moves:
                    risks=[exposed(state,m) for state in private_boards]
                    proposals_delta.append(sum(a*y for a,y in zip(w,risks))/sum(w)-sum(risks)/len(w))
                for sq in squares:
                    def category(piece):
                        return piece.lower() if piece.lower() in TYPES and piece.isupper()!=white else "-"
                    pieces=[category(board[sq]) for board,_ in states]
                    p0,p1=probabilities(pieces,native),probabilities(pieces,w)
                    truth=b.piece_at(sq)
                    label=category(truth.symbol()) if truth else "-"
                    y=np.array([c==label for c in TYPES+"-"])
                    found.append(dict(ply=f["ply"],square=sq,label=label,
                        raw=p0.tolist(),weighted=p1.tolist(),gain=float(((p0-y)**2-(p1-y)**2).sum()),
                        maxRiskChange=max(map(abs,proposals_delta),default=0.),original=r["move"]))
        b.push_uci(nxt["move"])
    return dict(study=study,id=s["id"],op=s["opponent"],seed=s["seed"],color=s["color"],observations=found,
                trace=sha(folder/"candidate.jsonl"),replay=sha(folder/"replay.json"))


def main():
    spec=read(DESIGN)
    raw=spec["publicPromotionWeights"]
    prior={k:v/sum(raw.values()) for k,v in raw.items()}
    jobs=[(n,s,prior) for n in spec["independentSources"] for s in read(ROOT/"results"/n/"protocol.json")["games"] if s["stage"]=="population"]
    with ProcessPoolExecutor(6) as pool:
        games=list(pool.map(inspect,jobs))
    assert len(games)==96
    active=[g for g in games if g["observations"]]
    families={(r["study"],r["op"],r["seed"]) for r in active}
    rng=np.random.default_rng(114830001)
    gs=defaultdict(lambda:defaultdict(list))
    opponents=defaultdict(list)
    for g in games:
        obs=g["observations"]
        gain=float(np.mean([o["gain"] for o in obs])) if obs else 0.
        gs[g["study"],g["op"]][g["seed"]].append((gain,int(bool(obs))))
        if obs:opponents[g["op"]].append(gain)
    nums=np.zeros(5000); dens=np.zeros(5000)
    for per_seed in gs.values():
        assert all(len(pair)==2 for pair in per_seed.values())
        pairs=np.array([np.sum(v,axis=0) for v in per_seed.values()])
        sampled=pairs[rng.integers(len(pairs),size=(5000,len(pairs)))].sum(1)
        nums+=sampled[:,0]; dens+=sampled[:,1]
    interval=np.quantile(nums[dens>0]/dens[dens>0],[.025,.975]).tolist() if any(dens>0) else None
    groupmeans={k:float(np.mean(v)) for k,v in opponents.items()}
    result=dict(games=len(games),activeGames=len(active),families=len(families),
                activeSquares=sum(len(g["observations"]) for g in active),
                affectedGamesMeanGain=float(np.mean([np.mean([o["gain"] for o in g["observations"]]) for g in active])) if active else None,
                interval=interval,opponentMean=groupmeans,
                labels=Counter(o["label"] for g in active for o in g["observations"]),
                maxActionRiskChange=max((o["maxRiskChange"] for g in active for o in g["observations"]),default=0.),
                passed=bool(len(families)>=8 and interval and interval[0]>0 and min(groupmeans.values())>=0),
                cases=games,design=sha(DESIGN))
    save(ROOT/"results/promotion-sibling-diagnostic-rc1.json",result)
    print(json.dumps({k:v for k,v in result.items() if k!="cases"},indent=2))


if __name__=="__main__":
    with compute_slot("private promotion-type prior on independent replay cohorts"):
        main()
