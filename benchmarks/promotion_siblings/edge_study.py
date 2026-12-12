"""Private predecessor forecast followed by an offline referee audit of every activation."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys
import time
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, observation, position_key
from benchmarks.checkpoint_rollouts.escape_support import exposed
from benchmarks.private_danger.predict import proposals
from benchmarks.promotion_siblings.edge import distribution,TYPES
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.compute_slot import compute_slot

DESIGN=ROOT/"benchmarks/plans/promotion-edge-rc1.json"


def category(board,square,white):
    p=board.piece_at(square)
    return p.symbol().lower() if p and p.color!=white and p.symbol().lower() in TYPES else "-"


def inspect(job):
    base,game=job
    folder=base/game["id"]/"game"
    assert read(folder/"audit.json")["passed"] and read(folder/"summary.json")["failure"] is None
    frames=read(folder/"replay.json")["frames"]
    records={r["ply"]:r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())}
    white=game["color"]=="white"
    b=FowBoard()
    rows=[]
    for f,nxt in zip(frames,frames[1:]):
        ply=f["ply"]
        if ply in records and ply-2 in records:
            previous=records[ply-2]
            roots=previous.get("roots") or []
            if roots:
                start=time.perf_counter()
                assert len(roots)<=32 and previous["move"]==frames[ply-1]["move"]
                weighted,squares=distribution(roots,white,previous["move"],frames[ply-1][game["color"]],f[game["color"]])
                elapsed=time.perf_counter()-start
                if squares:
                    private=[FowBoard(fen) for fen in weighted]
                    weights=np.array(list(weighted.values()))
                    weights/=weights.sum(0)
                    assert np.allclose(weights.sum(0),1)
                    changes=[]
                    for m in proposals(records[ply]):
                        losing=np.array([exposed(x,m) for x in private]).astype(float)
                        p=np.sum(weights*losing[:,None],axis=0)
                        changes.append(float(p[1]-p[0]))
                    predictions={}
                    for sq in squares:
                        pieces=[category(board,sq,white) for board in private]
                        pred=np.array([weights[np.array(pieces)==c].sum(0) for c in TYPES+"-"]).T
                        predictions[sq]=pred
                    # Referee-only measurements start after all scores are computed.
                    assert f[game["color"]]==observation(b,white)
                    for sq,pred in predictions.items():
                        actual=category(b,sq,white)
                        label=np.array([c==actual for c in TYPES+"-"])
                        rows.append(dict(ply=ply,square=sq,label=actual,raw=pred[0].tolist(),weighted=pred[1].tolist(),
                          gain=float(np.sum((pred[0]-label)**2-(pred[1]-label)**2)),
                          truthCovered=any(position_key(board)==position_key(b) for board in private),
                          actuallyPromoted=len(f["move"])==5 and f["move"][2:4]==__import__("chess").square_name(sq),
                          elapsed=elapsed,maxRiskChange=max(map(abs,changes),default=0.)))
        b.push_uci(nxt["move"])
    return dict(id=game["id"],seed=game["seed"],op=game["opponent"],color=game["color"],cases=rows,
                trace=sha(folder/"candidate.jsonl"),replay=sha(folder/"replay.json"))


def main():
    base=ROOT/"results"/read(DESIGN)["source"]
    jobs=[(base,g) for g in read(base/"protocol.json")["games"] if g["stage"]=="population"]
    with ProcessPoolExecutor(8) as pool:
        games=list(pool.map(inspect,jobs))
    group=defaultdict(lambda:defaultdict(list))
    means=defaultdict(list)
    affected=[]
    cases=[]
    for g in games:
        rows=g["cases"]
        avg=float(np.mean([s["gain"] for s in rows])) if rows else 0.
        group[g["op"]][g["seed"]].append([avg,int(bool(rows))])
        cases.extend(rows)
        if rows:
            affected.append(g)
            means[g["op"]].append(avg)
    rng=np.random.default_rng(114850001)
    nums=np.zeros(5000)
    dens=np.zeros(5000)
    for seeds in group.values():
        assert all(len(v)==2 for v in seeds.values())
        pairs=np.array([np.sum(p,axis=0) for p in seeds.values()])
        draws=pairs[rng.integers(len(pairs),size=(5000,len(pairs)))].sum(1)
        nums+=draws[:,0];dens+=draws[:,1]
    interval=np.quantile(nums[dens>0]/dens[dens>0],[.025,.975]).tolist() if any(dens>0) else None
    opmean={k:float(np.mean(v)) for k,v in means.items()}
    count=len({(g["op"],g["seed"]) for g in affected})
    delta=max((s["maxRiskChange"] for s in cases),default=0.)
    report=dict(games=len(games),families=count,activeGames=len(affected),squares=len(cases),
         truePromotionCases=sum(s["actuallyPromoted"] for s in cases),truthCoveredCases=sum(s["truthCovered"] for s in cases),
         labels=Counter(s["label"] for s in cases),gain=float(np.mean([x for vs in means.values() for x in vs])) if means else None,
         pairedInterval=interval,groupMeans=opmean,maxActionRiskChange=delta,
         activeMedianSeconds=float(np.median([s["elapsed"] for s in cases])) if cases else None,
         passed=bool(count>=8 and interval and interval[0]>0 and min(opmean.values())>=0 and delta>=.01),
         records=games,design=sha(DESIGN))
    save(ROOT/"results/promotion-edge-rc1.json",report)
    print(json.dumps({k:v for k,v in report.items() if k!="records"},indent=2))


if __name__=="__main__":
    with compute_slot("opponent promotion edge private re-enumeration"):
        main()
