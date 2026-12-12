"""Reproduce the failed V2 contract for diagnosis, never select a candidate."""
import hashlib
import json
from pathlib import Path
import random
import sys
import time
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'.build/suffix-witness-20261113-v2/native'),str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.suffix_witness.probe_v2 import event,canon
import chess
import fow_rust as native
from referee import FowBoard,fow_moves,observation

def main():
    plan=json.loads((ROOT/'benchmarks/plans/sketch5-suffix-witness-failure-review-2026-11-13-v1.json').read_text())
    with compute_slot(plan['id']):
        for path,digest in plan['hashes'].items():assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest
        rng=random.Random(plan['seed']);cases=[]
        starts=[chess.STARTING_FEN,'r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1',
            '4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1','4k3/P7/8/8/8/8/7p/4K3 w - - 0 1']
        for i in range(16):
            white=bool(i%2);b=FowBoard(starts[i//4]);start=b.fen(en_passant='fen')
            obs=[observation(b,white)];events=[];actual=[]
            for _ in range(2):
                move=rng.choice(list(fow_moves(b)));own=b.turn==white;b.push(move);actual.append(move.uci())
                text=observation(b,white);events.append(event(obs[-1],text,white,own,move.uci() if own else None));obs.append(text)
            expected={canon(start)}
            for ev,text in zip(events,obs[1:]):
                nxt=set()
                for fen in expected:
                    board=FowBoard(fen)
                    for move in fow_moves(board):
                        if ev[0] and (move.from_square,move.to_square,move.promotion or 0)!=ev[1]:continue
                        child=board.copy();child.push(move)
                        if observation(child,white)==text:nxt.add(canon(child.fen(en_passant='fen')))
                expected=nxt
            candidate=native.SuffixWitness([start],white,plan['seed']+i,4,4096)
            control=native.BoundedBelief([start],white,262144,plan['seed']+i)
            for ev in events:candidate.append(*ev);control.append(*ev)
            deadline=time.monotonic()+20
            while not candidate.finished():candidate.advance(1,4096);assert time.monotonic()<deadline
            while not control.finished():control.advance(1,4096);assert time.monotonic()<deadline
            got={w[0] for w in candidate.witnesses()};parent=set(control.get_by_index(list(range(control.size()))))
            row=dict(case=i,side=white,start=start,actual=actual,events=events,observations=obs,
                candidateCount=len(got),parentCount=len(parent),oracleCount=len(expected),
                candidateExtra=sorted(got-expected)[:4],candidateMissing=sorted(expected-got)[:4],
                parentExtra=sorted(parent-expected)[:4],parentMissing=sorted(expected-parent)[:4],
                candidateParentEqual=got==parent)
            cases.append(row)
            if got!=expected or parent!=expected:break
        out=ROOT/plan['output'];out.mkdir(exist_ok=False)
        (out/'review.json').write_text(json.dumps(dict(diagnosticOnly=True,failedSeedReplay=True,cases=cases),indent=2)+'\n')
        print(json.dumps(cases[-1],indent=2))

if __name__=='__main__':main()
