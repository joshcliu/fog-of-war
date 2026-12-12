"""Fixed-budget paired order learning; no development access while fitting."""
import argparse
from pathlib import Path
import sys,time
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import numpy as np
import torch
from benchmarks.joint_belief.fit import setup
from benchmarks.inventory_learning.ordered_data import ARMS,batch,game_loss,load_games,read,save,sha,direction
from research.selfplay.ordered_belief import OrderedBudgetBelief


def train(plan,arm,seed,output,device):
    setup();start=time.monotonic();assert arm in ARMS and seed in plan['fit']['seeds']
    assert plan['fit']['epochs']%2==0
    torch.manual_seed(seed);rng=np.random.default_rng(seed)
    games,opened=load_games(plan,'fit');model=OrderedBudgetBelief().to(device)
    if device=='cuda':
        assert torch.cuda.device_count()==1
        torch.cuda.set_per_process_memory_fraction(min(.9,12*1024**3/torch.cuda.get_device_properties(0).total_memory))
    with (output/'initial.pt').open('xb') as f:torch.save({k:v.detach().cpu().clone() for k,v in model.state_dict().items()},f)
    optimizer=torch.optim.Adam(model.parameters(),lr=plan['fit']['learningRate']);epochs=[]
    for epoch in range(1,plan['fit']['epochs']+1):
        model.train();order=rng.permutation(len(games));losses=[];direction_counts=[0,0];decision_counts=[0,0]
        for i in order:
            game=games[i];selected=direction(game['id'],epoch) if arm=='mixture' else 0
            direction_counts[selected]+=1;decision_counts[selected]+=sum(len(s['decisions']) for s in game['streams'])
        for at in range(0,len(order),plan['fit']['batchGames']):
            group=[games[i] for i in order[at:at+plan['fit']['batchGames']]]
            optimizer.zero_grad(set_to_none=True);loss=game_loss(*batch(model,group,device,arm,epoch))
            assert torch.isfinite(loss);loss.backward()
            for name,p in model.named_parameters():
                if name=='budget_projection.weight' and arm=='raw':assert p.grad is None
                else:assert p.grad is not None and torch.isfinite(p.grad).all()
            norm=torch.nn.utils.clip_grad_norm_(model.parameters(),plan['fit']['gradientCap']);assert torch.isfinite(norm)
            optimizer.step();losses.append(float(loss.detach()))
        checkpoint=output/f'epoch-{epoch:02d}.pt'
        with checkpoint.open('xb') as f:torch.save(dict(arm=arm,seed=seed,epoch=epoch,state={k:v.detach().cpu() for k,v in model.state_dict().items()}),f)
        record=dict(epoch=epoch,checkpoint=str(checkpoint.relative_to(ROOT)),sha256=sha(checkpoint),meanTrainingBatchLoss=float(np.mean(losses)),seconds=time.monotonic()-start,directionGameCounts=direction_counts,directionDecisionCounts=decision_counts,optimizerSteps=len(losses))
        save(output/f'epoch-{epoch:02d}.json',record);epochs.append(record);print(f'{arm} seed={seed} epoch={epoch} loss={record["meanTrainingBatchLoss"]:.6f}',flush=True)
    save(output/'result.json',dict(arm=arm,seed=seed,epochs=epochs,selected=epochs[-1],selectionRule='fixed-final-epoch',openedDataFiles=opened,developmentFilesOpened=0,initialSha256=sha(output/'initial.pt'),seconds=time.monotonic()-start,device=device,developmentOnly=True,strengthEvidence=False))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--arm',choices=ARMS,required=True);p.add_argument('--seed',type=int,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--device',choices=['cpu','cuda'],default='cpu');a=p.parse_args();train(read(a.plan),a.arm,a.seed,a.output,a.device)
