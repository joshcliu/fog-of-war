"""Replay each selected seat to see which actual losses the defender could certify."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, position_key, outcome
from benchmarks.compute_slot import compute_slot
from benchmarks.public_policy.private_stream import Stream
from benchmarks.scouting_value.study import read,save,checksum
from benchmarks.scouting_value.visible_losses import certified

PLAN=ROOT/"benchmarks/plans/local-own-visible-losses-2026-11-15-v1.json"


def analyze(g):
    r=read(ROOT/g["path"])
    side=g["side"];seat=int(side=="black")
    own_result="0-1" if seat else "1-0"
    stream=Stream(side)
    board=FowBoard();reps=Counter({position_key(board):1})
    stats=Counter(); examples=[]
    frames=r["frames"]
    for i,(old,new) in enumerate(zip(frames,frames[1:])):
        f=stream.observe(old[side],old["clocks"][seat])
        if f is not None:
            bad=certified(f["view"],side=="white",f["ep"],f["legal"])
            planned=new["move"]
            stream.record(planned)
            stats["decisions"]+=1
            stats["turnsWithCertifiedLoss"]+=bool(bad)
            stats["certifiedMoves"]+=len(bad)
            terminal=(i+2==len(frames) and r["reason"]=="King capturable" and r["result"]!=own_result)
            if planned in bad or terminal:
                true_safe=[]
                for m in fow_moves(board):
                    board.push(m);k=position_key(board);reps[k]+=1
                    end=outcome(board,reps)
                    if end is None or end[0] in (own_result,"1/2-1/2"):true_safe.append(m.uci())
                    reps[k]-=1;board.pop()
                assert bad.isdisjoint(true_safe)
                if planned in bad:assert terminal,(g,i,planned)
                stats["ownTerminalKingLoss"]+=terminal
                stats["certifiedChosen"]+=planned in bad
                stats["avoidableCertified"]+=(planned in bad and bool(true_safe))
                stats["avoidableOnActualBoard"]+=terminal and bool(true_safe)
                examples.append(dict(ply=i,move=planned,certified=sorted(bad),safe=sorted(true_safe),view=f["view"]))
        board.push_uci(new["move"]);reps[position_key(board)]+=1
    return dict(g,stats=stats,examples=examples)


def main():
    p=read(PLAN)
    for k,v in p["pins"].items():assert checksum(ROOT/k)==v
    out=ROOT/p["output"];out.mkdir(exist_ok=False);save(out/"protocol.json",p)
    with ProcessPoolExecutor(4) as pool:rows=list(pool.map(analyze,p["games"],chunksize=2))
    summaries={}
    for group in ("arena","linux"):
        matches=[r for r in rows if r["group"]==group]
        counts=sum((Counter(r["stats"]) for r in matches),Counter())
        summaries[group]=dict(games=len(matches),counts=counts)
    passed=all(summaries[g]["counts"]["avoidableCertified"]>=2 for g in summaries)
    save(out/"positions.json",rows); save(out/"result.json",dict(panels=summaries,passed=passed))
    print(summaries,passed)


if __name__=="__main__":
    with compute_slot("audit preventable visible king losses in frozen Fogitos arena and Linux games"):
        main()
