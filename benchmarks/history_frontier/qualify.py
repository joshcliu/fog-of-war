"""Check release and research components on identical public openings and private observations."""
import argparse
from collections import Counter
import json
from pathlib import Path
import random
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.live_belief.panel import event


def check(folder,arm):
    sys.path.insert(0,str(folder/"correctness/native"))
    import fow_rust
    side=True
    first=FowBoard()
    initial=first.fen()
    samples=0
    # Compare complete support against a separate rules implementation without terminal conditioning,
    # matching the frozen enumerator. Interrupt midway, append, and check every published endpoint.
    enabled=arm in ("deep","both")
    interleaved=0
    for seed in (109,271,983):
        rng=random.Random(seed)
        b=FowBoard()
        ledger=fow_rust.BoundedBelief([initial],side,262144,seed)
        expected={initial}
        prev=observation(b,side)
        for ply in range(4):
            own=b.turn==side
            m=rng.choice(sorted(fow_moves(b),key=lambda m:m.uci()))
            b.push(m)
            view=observation(b,side)
            ledger.append(*event(view,prev,side,m.uci() if own else None))
            assert ledger.size()==0
            children=set()
            for fen in expected:
                parent=FowBoard(fen)
                for a in ([m] if own and m in fow_moves(parent) else [] if own else fow_moves(parent)):
                    parent.push(a)
                    if observation(parent,side)==view:
                        children.add(parent.fen(en_passant="fen"))
                    parent.pop()
            # The native enumerator deliberately canonicalizes move counters.
            canon=lambda v: position_key(FowBoard(v))
            gold={canon(f) for f in children}
            ledger.advance(.1,7)
            partial=ledger.get_by_index(list(range(ledger.size())))
            assert all(canon(f) in gold for f in partial), (seed,ply,m.uci(),[canon(f) for f in partial if canon(f) not in gold][:2],list(gold)[:2])
            if ply!=2:
                while not ledger.finished():ledger.advance(.1,4096)
                sample=ledger.get_by_index(list(range(ledger.size())))
                matched={canon(f) for f in sample}
                assert matched==gold,(seed,ply,len(matched),len(gold),list(matched-gold)[:1], list(gold-matched)[:1])
                samples+=len(sample)
            if enabled:
                interleaved+=ledger.frontier_stats()[0]
            expected,prev=children,view
    if enabled:assert interleaved>0
    detail={}
    if arm in ("weight","both"):
        sys.path.insert(0,str(folder))
        import history_weights as w
        model=w.Kernel(folder)
        b=FowBoard()
        b.push_uci("e2e4")
        root=b.fen(en_passant="fen")
        view=observation(b,side)
        outcomes=Counter()
        for reply in fow_moves(b):
            b.push(reply)
            outcomes[observation(b,side)]+=1
            b.pop()
        seen=max(outcomes,key=outcomes.get)
        children=model.expand(root,side,seen,"")
        legal=sorted(fow_moves(b),key=lambda m:m.uci())
        oracle={}
        # Independent Python implementation of the frozen private move softmax.
        import math
        opponent_view=observation(b,b.turn)
        flip=0 if b.turn else 56
        squares=opponent_view if b.turn else "".join(opponent_view[i^56].swapcase() for i in range(64))
        alphabet="PNBRQKpnbrqk?-#"
        logits=[]
        for m in legal:
            src,dst=m.from_square^flip,m.to_square^flip
            mover="PNBRQK".index(squares[src])
            value=model.odds[src+64*dst]
            for i,center in enumerate((src,dst)):
                for j in range(9):
                    x,y=center%8+j%3-1,center//8+j//3-1
                    token=squares[y*8+x] if 0<=x<8 and 0<=y<8 else "#"
                    value+=model.head[((2*mover+i)*9+j)*15+alphabet.index(token)]
            logits.append(value)
        raw=[math.exp(v-max(logits)) for v in logits]
        probs=[.95*v/sum(raw)+.05/len(raw) for v in raw]
        for m,p in zip(legal,probs):
            b.push(m)
            if observation(b,side)==seen and not outcome(b,Counter()):
                oracle[b.fen(en_passant="fen")]=p
            b.pop()
        actual={fen:mass for fen,key,mass in children}
        assert actual.keys()==oracle.keys() and all(abs(actual[k]-v)<1e-10 for k,v in oracle.items())
        f=w.Filter(side,seed,model)
        f.events.extend([(view,"e2e4"),(seen,"")])
        f.work(time.monotonic()+2.)
        assert f.depth==2 and f.rows
        boards=[FowBoard(fen) for fen in sorted(actual)]
        weights=f.weights(boards)
        assert weights and abs(sum(weights)-len(boards))<1e-8, (len(boards),len(f.rows),list(actual.values())[:6],f.rows[:1],weights)
        for (fen,trail),p in f.rows:
            assert abs(p-actual[fen]/sum(actual.values()))<1e-10
        detail=dict(legalModelChildren=len(children),relativeWeightRange=[min(weights),max(weights)])
    return dict(verifiedEndpoints=samples,interleaved=interleaved,**detail)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    p.add_argument("arm")
    print(json.dumps(check(**vars(p.parse_args()))))
