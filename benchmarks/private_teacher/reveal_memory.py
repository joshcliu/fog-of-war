"""Intervene only on the GRU memory, keeping the same authentic event and legal moves."""
from collections import Counter
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.private_teacher.fit import read, stream, write
from benchmarks.private_teacher.reveal_fit import labels
from research.selfplay.bot import load
from research.selfplay.reveal_auxiliary import RevealHead
from research.selfplay.sequence_batched import sequence_batched


@torch.no_grad()
def measure(model, head, private):
    data=stream(private,'*')
    inputs=torch.from_numpy(data['features'])
    seq,local=sequence_batched(model,inputs[:,None])
    full=seq[:,0]
    # The current event still encodes observed pieces, rights, move history
    # features and the legal list. Only earlier recurrent memory disappears.
    reset,_=model.observe(inputs,model.initial_state(len(inputs)))
    stats={}
    d=data['times']
    ts,actions,labels_after=labels(private)
    labels_after=torch.as_tensor(labels_after,dtype=torch.long)
    for name,h in [('full',full),('reset',reset)]:
        logits,_=model.decision(h[d],local[d,0],torch.from_numpy(data['actions']),torch.from_numpy(data['mask']))
        nll=-logits.log_softmax(-1).gather(1,torch.tensor(data['labels'])[:,None]).squeeze(1)
        late=d>=40
        counts=Counter(eligible=len(d),moveNll=float(nll.sum()),late=int(late.sum()),lateMoveNll=float(nll[late].sum()))
        if head is not None and len(ts):
            output=head(h[ts],local[ts,0],torch.from_numpy(actions))
            identity=-output[...,1:].log_softmax(-1).gather(-1,labels_after.clamp_min(0)[...,None]).squeeze(-1)
            selected=(labels_after>=1)&(labels_after<=6)
            counts.update(dict(revealedEnemy=int(selected.sum()),enemyNll=float(identity[selected].sum())))
        stats[name]=counts
    return stats


def run(study):
    plan=read(study/'protocol.json')
    collection=ROOT/plan['collection']
    selection=read(study/'selection.json')
    seed=selection['validationWinner']
    aggregate={}
    for arm,chosen in selection['pairs'][str(seed)].items():
        model=load(ROOT/chosen['checkpoint']);head=None
        if arm=='reveal':
            head=RevealHead(plan['memorySize'])
            head.load_state_dict(torch.load(ROOT/chosen['head'],map_location='cpu',weights_only=True))
            head.eval()
        totals={k:Counter() for k in ('full','reset')}
        for s in read(collection/'protocol.json')['games']:
            if s['split']!='validation':continue
            for side in ('white','black'):
                if s['opponent']!='selfplay' and (side=='white')!=s['teacherWhite']:continue
                p=collection/f"game-{s['index']:04d}"/(side+'-private.json')
                for mode,t in measure(model,head,read(p)).items():
                    totals[mode].update(t)
        aggregate[arm]=totals
    return dict(seed=seed,validationFamilies=64,counts=aggregate,
                inference='Reset to zero immediately before each event. Board features, private action history encoded in those features, legal moves, labels and trained parameters identical. Descriptive sensitivity on validation, no game outcomes.')

if __name__=='__main__':
    torch.set_num_threads(1)
    with compute_slot('private-reveal-memory-intervention'):
        write(Path(sys.argv[2]),run(Path(sys.argv[1])))
