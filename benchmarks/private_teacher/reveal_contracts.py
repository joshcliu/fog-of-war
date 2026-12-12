"""Check both colors, private action alignment and the added gradient before dispatch."""
from copy import deepcopy
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import numpy as np
import torch
from benchmarks.private_teacher.fit import batch, predict, read, stream, write
from benchmarks.private_teacher.reveal_fit import labels, objectives
from benchmarks.compute_slot import compute_slot
from research.selfplay.model import Policy
from research.selfplay.private import PrivateStream
from research.selfplay.reveal_auxiliary import RevealHead, REVEALED


def run():
    torch.set_num_threads(1)
    torch.manual_seed(21400103)
    folder=ROOT/'results/sketch5-private-teacher-2026-11-14-v2/game-0179'
    rows=[]
    emergency=0
    for side in ('white','black'):
        source=read(folder/(side+'-private.json'))
        row=stream(source,read(folder/'result.json')['result'])
        row['reveals']=labels(source)
        plies,actions,targets=row['reveals']
        lookup={p:(a,y) for p,a,y in zip(plies,actions,targets)}
        tracker=PrivateStream(side=='white')
        for ply,view in enumerate(source['observations']):
            event=tracker.observe(view)
            if not event.own_turn:
                continue
            move=source['ownMoves'][str(ply)]
            if ply+1<len(source['observations']):
                a,y=lookup[ply]
                assert np.array_equal(a,event.actions[event.moves.index(move)])
                for square,(before,after) in enumerate(zip(view,source['observations'][ply+1])):
                    dst=tracker.canonical(square)
                    normalized=after if side=='white' else after.swapcase()
                    expected=-2 if before!='?' else -1 if after=='?' else REVEALED.index('O' if normalized.isupper() else normalized)
                    assert y[dst]==expected
                if source['decisions'][str(ply)]['source']=='emergency':
                    emergency+=1
                    assert ply not in row['times']
            tracker.record_move(move)
        rows.append(row)
    assert emergency>0
    model=Policy(); head=RevealHead()
    b=batch(rows,'cpu'); z,v=predict(model,b)
    reference=torch.nn.functional.cross_entropy(z,b['labels'])+.25*(v-b['values']).square().mean()
    loss=objectives(model,head,rows,'cpu',0)
    assert torch.equal(reference,loss)
    loss.backward()
    grad=model.memory.weight_hh.grad.clone()
    assert all(p.grad is None for p in head.parameters())
    model.zero_grad()
    objectives(model,head,rows,'cpu',.1).backward()
    assert torch.isfinite(model.memory.weight_hh.grad).all() and not torch.equal(grad,model.memory.weight_hh.grad)
    assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in head.parameters())
    return dict(passed=True, teacherStreams=2,emergencyExamples=emergency,unchangedControlLoss=True,
                observationsAndActionsCanonical=True,auxiliaryUpdatesActor=True)

if __name__=='__main__':
    with compute_slot('private-reveal-training-contracts'):
        write(Path(sys.argv[1]),run())
