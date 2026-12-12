"""Assess which immediate-loss labels for alternative moves are missing from search.
An exploratory referee audit of sealed private forecasts. No predictions feed the live checkpoint.
"""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard,fow_moves,observation
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha

SOURCE=ROOT/"results/local-contextual-history-2026-11-16-v1"
PANEL=ROOT/"results/sketch5-native-persistent-opponent-2026-11-16-v2/games"

def exposure_menu(b):
    actions={}
    for m in fow_moves(b):
        b.push(m)
        hero=b.king(not b.turn)
        actions[m.uci()]=int(hero is None or (b.king(b.turn) is not None and b.is_attacked_by(b.turn,hero)))
        b.pop()
    return actions

def game(entry):
    spec=entry["spec"];fname=spec["id"]+".json"
    assert sha(SOURCE/fname)==read(SOURCE/"sealed.json")["hashes"][spec["id"]]
    priv={r["ply"]:r for r in read(SOURCE/fname)["rows"]}
    tape=read(PANEL/spec["id"]/"game/replay.json")
    b=FowBoard();out=[]
    for frame in tape["frames"]:
        if frame["ply"]:b.push_uci(frame["move"])
        r=priv.get(frame["ply"])
        if r is None or not r["policies"][0]:continue
        assert observation(b,b.turn)==r["view"]
        native,uniform,learned=r["policies"]
        risk={};coverage={}
        for fen in uniform:
            assert fen in learned
            for m,d in exposure_menu(FowBoard(fen)).items():
                prob=(native.get(fen,0.),uniform[fen],learned[fen])
                counts=coverage.setdefault(m,[0.,0.,0.])
                hits=risk.setdefault(m,[0.,0.,0.])
                for j in range(3):
                    counts[j]+=prob[j]
                    if d:hits[j]+=prob[j]
        targets=exposure_menu(b)
        assessed={m:ys for m,ys in risk.items() if m in targets and min(coverage[m])>=1.-1e-8}
        errors=[sum((a[j]-targets[m])**2 for m,a in assessed.items())/len(assessed) for j in range(3)] if assessed else None
        danger=[m for m in assessed if targets[m]]
        misses=[[m for m in danger if assessed[m][j]==0] for j in (0,2)]
        out.append(dict(ply=r["ply"],eligible=len(assessed),menu=len(targets),exposures=len(danger),
                        played=r["own"],misses=misses,brier=errors))
    return dict(id=spec["id"],rows=out)

if __name__=="__main__":
    with compute_slot("label all alternative moves from the sealed private belief study"):
        out=ROOT/"results/local-context-action-labels-2026-11-16-v1";out.mkdir(exist_ok=False)
        games=read(SOURCE/"positions.json")
        save(out/"design.json",dict(purpose="Exploratory development audit after the original named diagnostic. For every contemporaneous nonempty native forecast in the 48 scored games, label every legal alternative that exists on the referee board and in every represented world. Compare unweighted all-move Brier and actual immediate exposures assigned exactly zero by native and by the expanded support. New support can only remove zero-risk false negatives on this common menu because both mixtures keep half native mass. No fitting, deployment decision or playing-strength claim.",input=sha(SOURCE/"sealed.json"),helper=sha(Path(__file__))))
        with ProcessPoolExecutor(max_workers=6) as pool:rows=list(pool.map(game,games))
        save(out/"labels.json",rows)
        r=[q for g in rows for q in g["rows"]]
        n=sum(q["exposures"] for q in r)
        review=dict(games=len(rows),decisions=len(r),legalAlternatives=sum(q["menu"] for q in r),assessed=sum(q["eligible"] for q in r),
            actualExposures=n,recordedActualExposures=sum(1 for g in games for q in g["rows"] if q.get("actualDanger")),
            missedByNative=sum(len(q["misses"][0]) for q in r),missedByUnion=sum(len(q["misses"][1]) for q in r),
            positionsWithExposure=sum(q["exposures"]>0 for q in r),positionsWithSafeAndExposed=sum(0<q["exposures"]<q["eligible"] for q in r),
            equalGameBrier=[sum(sum(q["brier"][j] for q in g["rows"] if q["brier"])/sum(bool(q["brier"]) for q in g["rows"])
                                    for g in rows)/len(rows) for j in range(3)])
        save(out/"review.json",review)
        print(review,flush=True)

