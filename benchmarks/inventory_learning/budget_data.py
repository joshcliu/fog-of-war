"""Matched budget-feature ablations on an explicitly frozen development split."""
import numpy as np
import torch

from benchmarks.inventory_learning.data import facts_from_private
from benchmarks.inventory_learning.learning_data import FIELDS, game_loss, metric, read, save, sha, ROOT
from research.selfplay.budget_belief import BudgetInputs
from research.selfplay.inventory_decoder import InventoryConstraints

ARMS = ('raw', 'inventory', 'budget')


def prepare(stream):
    """Cache exact binary-fraction features, without changing model semantics."""
    f = torch.tensor(stream['features'][stream['decisions']], dtype=torch.float32)
    target = torch.tensor(stream['targets'], dtype=torch.long)
    c = InventoryConstraints(f, facts_from_private(stream, stream['side']))
    assert np.array_equal(c.masks(target).numpy(), stream['inventory_masks'])
    values = BudgetInputs(c).teacher(target).numpy()
    compact = values.astype(np.float16)
    assert np.array_equal(compact.astype(np.float32), values)
    return dict(stream, budgets=compact)


def load_games(plan, split):
    index = read(ROOT/plan['dataIndex'])
    assert index['scope'] == 'development-only-original-training-families'
    games, opened = [], {}
    for row in index['games']:
        if row['split'] != split:
            continue
        assert row['originalSplit'] == 'train'
        streams = []
        for item in row['streams']:
            assert sha(ROOT/item['path']) == item['sha256']
            opened[item['path']] = item['sha256']
            with np.load(ROOT/item['path'], allow_pickle=False) as raw:
                assert set(raw.files) == FIELDS
                stream = {k:raw[k] for k in raw.files}
            stream['side'] = item['side']
            streams.append(prepare(stream))
        games.append(dict(id=row['id'], group=row['group'], split=split, streams=streams))
    if not games:
        raise ValueError('Empty development partition')
    return games, opened


def teacher(model, hidden, spatial, target, budgets, enabled):
    """Cache adapter; tested against the qualified private-constraint path."""
    if not enabled:
        return model.teacher_logits(hidden, spatial, target)
    context = model._contexts(hidden, spatial)
    if budgets.shape != (*target.shape, 30) or not torch.isfinite(budgets).all():
        raise ValueError('Invalid cached private-prefix budget features')
    previous = torch.full_like(target, 7)
    previous[:, 1:] = target[:, :-1]
    inputs = torch.cat((context, model.token(previous)), -1)
    encoded, _ = model.decoder(inputs+model.budget_projection(budgets.to(inputs.dtype)), hidden[None])
    return model.output(encoded)


def batch(model, games, device, arm):
    if arm not in ARMS:
        raise ValueError('Unknown budget comparison arm')
    streams = [s for g in games for s in g['streams']]
    features = np.zeros((max(len(s['features']) for s in streams), len(streams), 23, 8, 8), np.float32)
    times, players, targets, masks, counts, hidden_counts, budgets = [], [], [], [], [], [], []
    for i, stream in enumerate(streams):
        features[:len(stream['features']), i] = stream['features']
        times.extend(stream['decisions']); players.extend([i]*len(stream['decisions']))
        targets.append(stream['targets'])
        masks.append(stream['masks' if arm == 'raw' else 'inventory_masks'])
        budgets.append(stream['budgets'])
        counts.append(len(stream['decisions']))
        hidden_counts.extend((~stream['features'][stream['decisions'], 12]).sum((1,2)))
    states, spatial = model.sequence(torch.as_tensor(features, device=device))
    ti, pi = torch.as_tensor(times, device=device), torch.as_tensor(players, device=device)
    target = torch.as_tensor(np.concatenate(targets), dtype=torch.long, device=device)
    mask = torch.as_tensor(np.concatenate(masks), dtype=torch.bool, device=device)
    if not mask.gather(2, target[:,:,None]).all():
        raise ValueError('Target excluded by mask')
    raw = teacher(model, states[ti,pi], spatial[ti,pi], target,
                  torch.as_tensor(np.concatenate(budgets), dtype=torch.float32, device=device), arm == 'budget')
    logs = raw.masked_fill(~mask, -torch.inf).log_softmax(-1).gather(2, target[:,:,None]).squeeze(-1)
    hidden = torch.as_tensor(hidden_counts, device=device)
    return -logs.sum(-1)/hidden.clamp_min(1), hidden > 0, counts


@torch.no_grad()
def predict(model, games, arm, device='cpu', batch_games=4):
    model.eval(); rows = []
    for start in range(0, len(games), batch_games):
        group = games[start:start+batch_games]
        losses, valid, counts = batch(model, group, device, arm)
        losses, valid = losses.cpu().double().numpy(), valid.cpu().numpy()
        offset = 0
        for game in group:
            streams = []
            for s in game['streams']:
                n = len(s['decisions'])
                streams.append(dict(side=s['side'], times=s['decisions'].tolist(),
                    nll=losses[offset:offset+n].tolist(), valid=valid[offset:offset+n].tolist()))
                offset += n
            values = {}
            for phase, lower in (('all',0),('post',24),('late',80)):
                side_means = []
                for s in streams:
                    x = [v for t,v,k in zip(s['times'],s['nll'],s['valid']) if k and t >= lower]
                    if x: side_means.append(float(np.mean(x)))
                values[phase] = float(np.mean(side_means)) if side_means else None
            rows.append(dict(id=game['id'],group=game['group'],values=values,streams=streams))
        assert offset == len(losses)
    return rows
