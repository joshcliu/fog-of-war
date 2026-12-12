"""Fixed final epoch; development examples are never opened during fitting."""
import argparse
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
import numpy as np
import torch
from benchmarks.joint_belief.fit import setup
from benchmarks.inventory_learning.budget_data import ARMS, batch, game_loss, load_games, read, save, sha
from research.selfplay.budget_belief import BudgetBelief


def train(plan, arm, seed, output):
    setup(); started = time.monotonic()
    assert arm in ARMS and seed in plan['fit']['seeds']
    torch.manual_seed(seed); rng = np.random.default_rng(seed)
    games, opened = load_games(plan, 'fit')
    model = BudgetBelief()
    with (output/'initial.pt').open('xb') as f:
        torch.save({k:v.detach().clone() for k,v in model.state_dict().items()}, f)
    optimizer = torch.optim.Adam(model.parameters(), lr=plan['fit']['learningRate'])
    epochs = []
    for epoch in range(1,plan['fit']['epochs']+1):
        model.train(); order = rng.permutation(len(games)); losses = []
        for at in range(0,len(order),plan['fit']['batchGames']):
            group = [games[i] for i in order[at:at+plan['fit']['batchGames']]]
            optimizer.zero_grad(set_to_none=True)
            nll, valid, counts = batch(model, group, 'cpu', arm)
            loss = game_loss(nll, valid, counts)
            assert torch.isfinite(loss)
            loss.backward()
            assert all(p.grad is None or torch.isfinite(p.grad).all() for p in model.parameters())
            if arm == 'budget': assert model.budget_projection.weight.grad is not None
            else: assert model.budget_projection.weight.grad is None
            norm = torch.nn.utils.clip_grad_norm_(model.parameters(),plan['fit']['gradientCap'])
            assert torch.isfinite(norm)
            optimizer.step(); losses.append(float(loss.detach()))
        checkpoint = output/f'epoch-{epoch:02d}.pt'
        with checkpoint.open('xb') as f:
            torch.save(dict(arm=arm,seed=seed,epoch=epoch,state=model.state_dict()),f)
        record = dict(epoch=epoch, checkpoint=str(checkpoint.relative_to(ROOT)),sha256=sha(checkpoint),
                      meanTrainingBatchLoss=float(np.mean(losses)),seconds=time.monotonic()-started)
        save(output/f'epoch-{epoch:02d}.json',record); epochs.append(record)
        print(f'{arm} seed={seed} epoch={epoch} train_loss={record["meanTrainingBatchLoss"]:.6f}',flush=True)
    save(output/'result.json',dict(arm=arm,seed=seed,epochs=epochs,selected=epochs[-1],
        selectionRule='fixed-final-epoch',openedDataFiles=opened,developmentFilesOpened=0,
        initialSha256=sha(output/'initial.pt'),seconds=time.monotonic()-started,device='cpu',
        developmentOnly=True,strengthEvidence=False))


if __name__ == '__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--arm',choices=ARMS,required=True);p.add_argument('--seed',type=int,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    train(read(a.plan),a.arm,a.seed,a.output)
