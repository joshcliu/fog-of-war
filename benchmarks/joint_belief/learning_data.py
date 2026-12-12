"""Pinned private streams and game-balanced conditional placement loss."""
from pathlib import Path
import hashlib
import json

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
ARMS = ('inventory_control', 'joint')


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    with Path(path).open('x') as f:
        json.dump(value, f, indent=2, allow_nan=False)
        f.write('\n')


def load_games(folder, splits):
    index = read(folder / 'data-index.json')
    games = []
    opened = {}
    for row in index['games']:
        if row['split'] not in splits:
            continue
        streams = []
        for item in row['streams']:
            path = ROOT / item['path']
            assert sha(path) == item['sha256']
            opened[item['path']] = item['sha256']
            with np.load(path, allow_pickle=False) as raw:
                stream = {key: raw[key] for key in raw.files}
            assert set(stream) == {'features', 'enemy_totals', 'decisions', 'targets', 'masks'}
            assert len(stream['decisions']) == len(stream['targets']) == len(stream['masks'])
            stream['side'] = item['side']
            streams.append(stream)
        games.append(dict(id=row['id'], group=row['group'], split=row['split'], streams=streams))
    return games, opened


def batch(model, games, device, conditioned):
    """No outcome, opponent action or referee object enters the encoder."""
    streams = [s for g in games for s in g['streams']]
    maximum = max(len(s['features']) for s in streams)
    features = np.zeros((maximum, len(streams), 23, 8, 8), np.float32)
    times, players, targets, masks, counts, hidden_counts = [], [], [], [], [], []
    for i, stream in enumerate(streams):
        features[:len(stream['features']), i] = stream['features']
        times.extend(stream['decisions'])
        players.extend([i] * len(stream['decisions']))
        targets.append(stream['targets'])
        masks.append(stream['masks'])
        counts.append(len(stream['decisions']))
        selected = stream['features'][stream['decisions']]
        hidden_counts.extend((~selected[:, 12]).sum((1, 2)))
    features = torch.as_tensor(features, device=device)
    states, spatial = model.sequence(features)
    time_ids = torch.as_tensor(times, device=device)
    player_ids = torch.as_tensor(players, device=device)
    target = torch.as_tensor(np.concatenate(targets), dtype=torch.long, device=device)
    legal = torch.as_tensor(np.concatenate(masks), dtype=torch.bool, device=device)
    # Teacher labels enter only the decoder's strictly previous-token input.
    raw = model.teacher_logits(states[time_ids, player_ids], spatial[time_ids, player_ids], target,
                               conditioned=conditioned)
    logp = raw.masked_fill(~legal, -torch.inf).log_softmax(-1).gather(2, target[:, :, None]).squeeze(-1)
    hidden_count = torch.as_tensor(hidden_counts, dtype=torch.long, device=device)
    nll = -logp.sum(-1) / hidden_count.clamp_min(1)
    return nll, hidden_count > 0, counts


def game_loss(nll, valid, counts):
    if len(counts) % 2:
        raise ValueError('Expected both private perspectives of every game')
    pieces = list(zip(nll.split(counts), valid.split(counts)))
    games = []
    for i in range(0, len(pieces), 2):
        sides = [loss[keep].mean() for loss, keep in pieces[i:i+2] if keep.any()]
        if sides:
            games.append(torch.stack(sides).mean())
    if not games:
        raise ValueError('Batch has no hidden placement targets')
    return torch.stack(games).mean()


@torch.no_grad()
def predict(model, games, device, conditioned, batch_games=4):
    model.eval()
    result = []
    for start in range(0, len(games), batch_games):
        group = games[start:start+batch_games]
        losses, keep, counts = batch(model, group, device, conditioned)
        losses = losses.cpu().double().numpy()
        keep = keep.cpu().numpy()
        at = 0
        for game in group:
            sides = []
            for stream in game['streams']:
                n = len(stream['decisions'])
                sides.append(dict(side=stream['side'], times=stream['decisions'].tolist(),
                                  nll=losses[at:at+n].tolist(), valid=keep[at:at+n].tolist()))
                at += n
            values = {}
            for phase in ('all', 'post', 'late'):
                minimum = {'all': 0, 'post': 24, 'late': 80}[phase]
                means = []
                for side in sides:
                    selected = [x for t, x, k in zip(side['times'], side['nll'], side['valid']) if k and t >= minimum]
                    if selected:
                        means.append(float(np.mean(selected)))
                values[phase] = float(np.mean(means)) if means else None
            result.append(dict(id=game['id'], group=game['group'], values=values, streams=sides))
        assert at == len(losses)
    return result


def metric(rows, phase='post'):
    values = [r['values'][phase] for r in rows if r['values'][phase] is not None]
    if not values:
        raise ValueError('No eligible games for selection/evaluation')
    return float(np.mean(values))
