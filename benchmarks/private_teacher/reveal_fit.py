"""Matched, validation-only fits of an optional action-conditioned reveal objective."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import chess
import numpy as np
import torch
from torch.nn import functional as F
from benchmarks.private_teacher.fit import batch, evaluate, load_split, read, sha, write
from research.selfplay.model import Policy
from research.selfplay.private import PROMOTIONS
from research.selfplay.reveal_auxiliary import RevealHead, post_move_targets, reveal_loss
from research.selfplay.sequence_batched import sequence_batched


def labels(private):
    white = private['side'] == 'white'
    flip = 0 if white else 56
    views = private['observations']
    plies, actions, targets = [], [], []
    for ply in range(0 if white else 1, len(views) - 1, 2):
        decision = private['decisions'][str(ply)]
        if not decision['teacher']:
            continue
        move = chess.Move.from_uci(private['ownMoves'][str(ply)])
        assert move.uci() == decision['move'] and move.uci() in decision['legal']
        plies.append(ply)
        actions.append([move.from_square ^ flip, move.to_square ^ flip, PROMOTIONS.index(move.promotion)])
        targets.append(post_move_targets(views[ply], views[ply + 1], white))
    return (np.asarray(plies, dtype=np.int64), np.asarray(actions, dtype=np.int64).reshape(-1, 3),
            np.asarray(targets, dtype=np.int8).reshape(-1, 64))


def load_augmented(collection, split):
    rows, files = load_split(collection, split)
    sources = {s['family']: collection / f"game-{s['index']:04d}"
               for s in read(collection / 'protocol.json')['games'] if s['split'] == split}
    for row in rows:
        path = sources[row['family']] / (row['side'] + '-private.json')
        row['reveals'] = labels(read(path))
    return rows, files


def reveal_batch(rows, device):
    plies, streams, actions, targets = [], [], [], []
    for i, row in enumerate(rows):
        t, a, y = row['reveals']
        plies.append(t)
        streams.append(np.full_like(t, i))
        actions.append(a)
        targets.append(y)
    return tuple(torch.as_tensor(np.concatenate(parts), dtype=torch.long, device=device)
                 for parts in (plies, streams, actions, targets))


def objectives(model, head, rows, device, auxiliary):
    b = batch(rows, device)
    hidden, spatial = sequence_batched(model, b['features'])
    idx = (b['times'], b['streams'])
    logits, values = model.decision(hidden[idx], spatial[idx], b['actions'], b['mask'])
    loss = F.cross_entropy(logits, b['labels'])
    valid = b['valueMask']
    if valid.any():
        loss = loss + .25 * (values[valid] - b['values'][valid]).square().mean()
    if auxiliary:
        plies, streams, actions, targets = reveal_batch(rows, device)
        if len(plies):
            predictions = head(hidden[plies, streams], spatial[plies, streams], actions)
            loss = loss + auxiliary * reveal_loss(predictions, targets)
    return loss


def state_digest(model):
    digest = hashlib.sha256()
    for name, value in sorted(model.state_dict().items()):
        digest.update(name.encode())
        digest.update(value.detach().contiguous().cpu().numpy().tobytes())
    return digest.hexdigest()


def train(plan, seed, arm):
    assert seed in plan['trainingSeeds'] and arm in ('control', 'reveal')
    assert torch.cuda.device_count() == 1
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.allow_tf32 = torch.backends.cuda.matmul.allow_tf32 = False
    torch.cuda.set_per_process_memory_fraction(min(.9, 24 * 1024**3 / torch.cuda.get_device_properties(0).total_memory))
    collection = ROOT / plan['collection']
    training, train_inputs = load_augmented(collection, 'train')
    validation, val_inputs = load_split(collection, 'validation')
    assert not set(r['family'] for r in training) & set(r['family'] for r in validation)
    out = ROOT / plan['output'] / f'{arm}-{seed}'
    out.mkdir(exist_ok=False)
    write(out / 'inputs.json', dict(train=train_inputs, validation=val_inputs))
    torch.manual_seed(seed)
    model = Policy(plan['memorySize']).cuda()
    head = RevealHead(plan['memorySize']).cuda()
    optimizer = torch.optim.AdamW(list(model.parameters()) + list(head.parameters()),
                                  lr=plan['learningRate'], weight_decay=plan['weightDecay'])
    initial = state_digest(model)
    rng = np.random.default_rng(seed)
    orders = hashlib.sha256()
    best = None
    began = time.monotonic()
    for epoch in range(1, plan['epochs'] + 1):
        order = rng.permutation(len(training))
        orders.update(order.astype('<i8').tobytes())
        model.train()
        for start in range(0, len(order), plan['batchStreams']):
            rows = [training[i] for i in order[start:start + plan['batchStreams']]]
            optimizer.zero_grad(set_to_none=True)
            loss = objectives(model, head, rows, 'cuda', plan['coefficients'][arm])
            assert torch.isfinite(loss)
            loss.backward()
            # Hold actor clipping identical to the control; clip auxiliary parameters separately.
            assert torch.isfinite(torch.nn.utils.clip_grad_norm_(model.parameters(), 1.))
            if arm == 'reveal':
                assert torch.isfinite(torch.nn.utils.clip_grad_norm_(head.parameters(), 1.))
            optimizer.step()
        metrics = evaluate(model, validation, 'cuda', plan['batchStreams'])
        row = dict(epoch=epoch, validation=metrics)
        checkpoint = out / f'epoch-{epoch:03d}.pt'
        with checkpoint.open('xb') as handle:
            torch.save(dict(state={k: v.detach().cpu() for k, v in model.state_dict().items()},
                            memorySize=plan['memorySize'], seed=seed,
                            epoch=epoch, kind='private-teacher-reveal-study'), handle)
        row.update(checkpoint=str(checkpoint.relative_to(ROOT)), sha256=sha(checkpoint))
        if best is None or metrics['nll'] < best['validation']['nll']:
            best = row
            if arm == 'reveal':
                hp = out / f'head-{epoch:03d}.pt'
                with hp.open('xb') as handle:
                    torch.save({k: v.cpu() for k, v in head.state_dict().items()}, handle)
                best['head'] = str(hp.relative_to(ROOT))
                best['headSha256'] = sha(hp)
        write(out / f'epoch-{epoch:03d}.json', row)
    write(out / 'result.json', dict(selected=best, seed=seed, arm=arm, initialActor=initial,
                                    orderDigest=orders.hexdigest(), seconds=time.monotonic()-began,
                                    batchesPerEpoch=(len(training)+plan['batchStreams']-1)//plan['batchStreams'],
                                    peakGpuBytes=torch.cuda.max_memory_allocated(), testAccess=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--seed', type=int, required=True)
    parser.add_argument('--arm', choices=['control','reveal'], required=True)
    args = parser.parse_args()
    train(read(args.plan), args.seed, args.arm)
