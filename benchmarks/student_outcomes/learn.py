"""Post-game Monte Carlo control variates and a single on-policy actor update."""
from collections import Counter
import copy
import math

import numpy as np
import torch
from .rollouts import FowBoard, Student, fow_moves, observation, outcome, position_key
from research.selfplay.private import SYMBOLS, pad_actions


def board_summary(text, white):
    """Equal-size piece counts and coarse locations from either information source."""
    cells = np.zeros((12, 16), dtype=np.float64)
    for square, piece in enumerate(text):
        if piece in SYMBOLS:
            sq = square if white else square ^ 56
            cells[SYMBOLS.index(piece if white else piece.swapcase()), (sq // 16) * 4 + (sq % 8) // 2] += 1
    return cells.ravel()


@torch.no_grad()
def audit_and_encode(model, row):
    spec = row['spec']
    side = spec['studentWhite']
    student = Student(model, side, spec['seed'])
    board = FowBoard()
    reps = Counter({position_key(board): 1})
    private, full, turns = [], [], []
    target = {'1-0': 1., '1/2-1/2': 0., '0-1': -1.}[row['result']] * (1 if side else -1)
    assert len(row['moves']) == len(row['observations'])
    for ply, uci in enumerate(row['moves']):
        assert outcome(board, reps) is None
        view = observation(board, side)
        assert view == row['observations'][ply]
        student.observe(view)
        if board.turn == side:
            event = student.event
            assert set(event.moves) == {m.uci() for m in fow_moves(board)}
            h = student.hidden.detach().clone()
            z = student.spatial.detach().clone()
            move, logp, _ = student.choose()
            recorded = row['studentChoices'][len(turns)]
            assert move == uci == recorded['move'] and recorded['ply'] == ply
            assert abs(logp - recorded['logp']) < 2e-5
            # Both critics know which fixed population member is in this training game.
            # Neither the position nor the opponent ID enters the actor.
            common = np.r_[h[0].numpy(), [spec['opponent'] == name for name in ('mirror', 'capture', 'release')],
                           min(ply / 160, 2.), float(side)]
            truth = ''.join(p.symbol() if (p := board.piece_at(s)) else '-' for s in range(64))
            private.append(np.r_[common, board_summary(view, side)])
            full.append(np.r_[common, board_summary(truth, side)])
            turns.append((h, z, event, event.moves.index(uci), logp))
        board.push_uci(uci)
        reps[position_key(board)] += 1
    assert (row['result'], row['reason']) == outcome(board, reps)
    assert len(turns) == len(row['studentChoices'])
    return dict(spec=spec, private=np.array(private), full=np.array(full), turns=turns, target=target)


def fit_ridge(games, key, penalty):
    # Equal total weight per game keeps a 180-ply draw from dominating the fit.
    X = np.vstack([g[key] for g in games])
    y = np.concatenate([np.full(len(g['turns']), g['target']) for g in games])
    w = np.concatenate([np.full(len(g['turns']), 1 / len(g['turns'])) for g in games])
    mu = np.average(X, axis=0, weights=w)
    scale = np.maximum(.1, np.sqrt(np.average((X - mu)**2, axis=0, weights=w)))
    mean = np.average(y, weights=w)
    Z = (X - mu) / scale
    weighted = torch.from_numpy(Z * np.sqrt(w)[:, None])
    centered = torch.from_numpy((y - mean) * np.sqrt(w))
    gram = weighted.T @ weighted + penalty * torch.eye(X.shape[1], dtype=weighted.dtype)
    coef = torch.linalg.solve(gram, weighted.T @ centered).numpy()
    assert np.all(np.isfinite(coef))
    def predict(values):
        prediction = ((values - mu) / scale * coef).sum(axis=1) + mean
        assert np.all(np.isfinite(prediction))
        return np.clip(prediction, -1., 1.)
    return predict


def actor_update(model, games, key, plan, out):
    student = copy.deepcopy(model)
    student.requires_grad_(False)
    student.actor.requires_grad_(True)
    # Freeze memory and the encoder. Their saved outputs come only from the private stream.
    optimizer = torch.optim.Adam(student.actor.parameters(), lr=plan['actorLearningRate'])
    optimizer.zero_grad()
    magnitude = 0.
    for game in games:
        events = game['turns']
        actions, mask = pad_actions([e[2] for e in events])
        logits, _ = student.decision(torch.cat([e[0] for e in events]), torch.cat([e[1] for e in events]),
                                     torch.from_numpy(actions), torch.from_numpy(mask))
        chosen = torch.tensor([e[3] for e in events])
        logp = logits.log_softmax(-1)[torch.arange(len(events)), chosen]
        assert torch.max(torch.abs(logp.detach() - torch.tensor([e[4] for e in events]))) < 3e-5
        adv = torch.as_tensor(game['target'] - game[key+'Baseline'], dtype=logp.dtype)
        # Sum within each trajectory, average over games. Length normalization of
        # the actor objective would reweight trajectories according to their outcomes.
        loss = -(logp * adv).sum() / len(games)
        loss.backward()
        magnitude += float(loss.detach())
    norm = float(torch.nn.utils.clip_grad_norm_(student.actor.parameters(), 1.))
    assert math.isfinite(norm) and norm > 0
    optimizer.step()
    assert all(torch.isfinite(p).all() for p in student.parameters())
    path = out / (key+'-actor.pt')
    with path.open('xb') as f:
        torch.save(dict(memorySize=student.memory_size, state=student.state_dict()), f)
    return dict(loss=magnitude, unclippedGradientNorm=norm, checkpoint=path.name)


def fit(games, model, plan, out):
    from benchmarks.belief_value.data import sha, save
    train = [g for g in games if g['spec']['split'] == 'train']
    valid = [g for g in games if g['spec']['split'] == 'validation']
    assert len(train) == 192 and len(valid) == 64
    rows = []
    arms = {}
    for key in ('private', 'full'):
        for fold in range(4):
            estimator = fit_ridge([g for g in train if g['spec']['fold'] != fold], key, plan['ridge'])
            for g in train:
                if g['spec']['fold'] == fold:
                    g[key+'Baseline'] = estimator(g[key])
        final = fit_ridge(train, key, plan['ridge'])
        for g in valid:
            pred = final(g[key])
            g[key+'Error'] = float(np.mean((g['target'] - pred)**2))
        arms[key] = actor_update(model, train, key, plan, out)
        arms[key]['sha256'] = sha(out / arms[key]['checkpoint'])
    for g in valid:
        rows.append(dict(index=g['spec']['index'], opponent=g['spec']['opponent'], points=(g['target']+1)/2,
                         privateMSE=g['privateError'], fullMSE=g['fullError']))
    # Resample color pairs within opponent. All metrics are averaged over games.
    pairs = {}
    for a,b in zip(rows[::2],rows[1::2]):
        assert a['opponent']==b['opponent'] and a['index']+1==b['index']
        pairs.setdefault(a['opponent'], []).append(np.mean([r['fullMSE']-r['privateMSE'] for r in (a,b)]))
    rng = np.random.default_rng(plan['bootstrapSeed'])
    draws = sum(rng.choice(vals,(10000,len(vals)),replace=True).sum(1) for vals in pairs.values()) / (len(rows)/2)
    interval = np.quantile(draws,[.025,.975]).tolist()
    result = dict(arms=arms,validation=rows, meanMSE={key:np.mean([r[key+'MSE'] for r in rows]) for key in arms},
                  pairedDelta95=interval, privilegedBaselineGate=interval[1]<0,
                  strengthGames=0, outcomeTrainingGames=len(train), criticValidationGames=len(valid))
    save(out/'comparison.json',result)
    return result
