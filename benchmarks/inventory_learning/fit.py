"""Eight fixed epochs, validation-only selection, identical paired seeds."""
import argparse
from pathlib import Path
import os
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
import torch
from research.selfplay.joint_belief import JointBelief
from benchmarks.inventory_learning.learning_data import ARMS, batch, game_loss, load_games, metric, predict, read, save, sha


def setup():
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.backends.cudnn.benchmark = False
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False


def train(plan, arm, seed, output, device):
    setup()
    start = time.monotonic()
    spec = plan['fit']
    assert arm in ARMS and seed in spec['seeds']
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    if device == 'cuda':
        assert torch.cuda.device_count() == 1
        torch.cuda.set_per_process_memory_fraction(min(.9, 12*1024**3 / torch.cuda.get_device_properties(0).total_memory))
    folder = ROOT / plan['output']
    train_games, train_opened = load_games(folder, {'train'})
    validation, validation_opened = load_games(folder, {'validation'})
    model = JointBelief().to(device)
    initial = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
    with (output / 'initial.pt').open('xb') as f:
        torch.save(initial, f)
    optimizer = torch.optim.Adam(model.parameters(), lr=spec['learningRate'])
    epochs = []
    for epoch in range(1, spec['epochs'] + 1):
        model.train()
        order = rng.permutation(len(train_games))
        losses = []
        for at in range(0, len(order), spec['batchGames']):
            group = [train_games[i] for i in order[at:at+spec['batchGames']]]
            optimizer.zero_grad(set_to_none=True)
            nll, valid, counts = batch(model, group, device, arm)
            loss = game_loss(nll, valid, counts)
            assert torch.isfinite(loss)
            loss.backward()
            norm = torch.nn.utils.clip_grad_norm_(model.parameters(), spec['gradientCap'])
            assert torch.isfinite(norm)
            optimizer.step()
            losses.append(float(loss.detach().cpu()))
        predictions = predict(model, validation, device, inventory=True, batch_games=spec['batchGames'])
        validation_path = output / f'validation-{epoch:02d}.json'
        save(validation_path, predictions)
        path = output / f'epoch-{epoch:02d}.pt'
        with path.open('xb') as f:
            torch.save(dict(arm=arm, seed=seed, epoch=epoch,
                            state={k: v.detach().cpu() for k, v in model.state_dict().items()}), f)
        record = dict(epoch=epoch, checkpoint=str(path.relative_to(ROOT)), sha256=sha(path),
            validationPath=str(validation_path.relative_to(ROOT)), validationSha256=sha(validation_path),
            validationPostNll=metric(predictions), meanTrainingBatchLoss=float(np.mean(losses)),
            seconds=time.monotonic()-start)
        epochs.append(record)
        save(output / f'epoch-{epoch:02d}.json', record)
        print(f'{arm} seed={seed} epoch={epoch} validation_post_nll={record["validationPostNll"]:.6f}', flush=True)
    selected = min(epochs, key=lambda x: (x['validationPostNll'], x['epoch']))
    save(output / 'result.json', dict(arm=arm, seed=seed, epochs=epochs, selected=selected,
        openedDataFiles={**train_opened, **validation_opened}, testFilesOpened=0,
        initialSha256=sha(output / 'initial.pt'), seconds=time.monotonic()-start,
        trainingConstraint=arm, validationConstraint='inventory', device=device, torch=torch.__version__, cpus=sorted(os.sched_getaffinity(0)) if hasattr(os, 'sched_getaffinity') else None))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--arm', choices=ARMS, required=True)
    parser.add_argument('--seed', type=int, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--device', choices=('cpu', 'cuda'), required=True)
    args = parser.parse_args()
    train(read(args.plan), args.arm, args.seed, args.output, args.device)
