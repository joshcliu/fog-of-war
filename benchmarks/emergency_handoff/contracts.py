"""Check the handoff on a training prefix and deterministic, independently reconstructed private inputs."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.emergency_handoff.continuation import HandoffPolicy, prefix
from benchmarks.belief_value.data import read
from research.selfplay.bot import load


def main():
    import torch
    torch.set_num_threads(1)
    p=read(ROOT/'benchmarks/plans/sketch5-student-outcomes-2026-11-14-v1.json')
    model=load(ROOT/p['model'])
    base=ROOT/'results/sketch5-private-teacher-2026-11-14-v2/game-0033'
    case=dict(side='black',ply=49)
    board,_,_,own,_=prefix(base,case)
    legal=sorted(m.uci() for m in __import__('referee').fow_moves(board))
    # Only exercise the actor's contract; do not inspect labels or outcomes for alternatives.
    for arm in ('lexical','capture','student'):
        choices=[]
        for _ in range(2):
            player=HandoffPolicy(False,arm,model,428)
            for n,v in enumerate(own['observations']):
                player.observe(v)
                if str(n) in own['ownMoves']:
                    player.record(own['ownMoves'][str(n)])
            uci,reported=player.choose()
            assert reported==legal and uci in legal
            player.record(uci)
            choices.append(uci)
        assert choices[0]==choices[1]
        if arm=='lexical':
            assert choices[0]==min(legal)
    print('Matched legal set and deterministic private replay for all three arms.')


if __name__=='__main__':
    with compute_slot('emergency-handoff-actor-contract'):
        main()
