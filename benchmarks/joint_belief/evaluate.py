"""Teacher likelihood and free-running samples from validation-sealed weights."""
import argparse
from collections import defaultdict
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import chess
import numpy as np
import torch
from benchmarks.joint_belief.fit import setup
from benchmarks.joint_belief.learning_data import load_games, metric, predict, read, save, sha
from research.selfplay.joint_belief import Constraints, JointBelief
from referee import FowBoard, observation
from uniform_random import infer_en_passant


def view_from_private(features, side):
    flat = features.reshape(23, 64)
    result = ['?'] * 64
    for canonical in range(64):
        square = canonical if side == 'white' else canonical ^ 56
        if flat[12, canonical]:
            pieces = np.flatnonzero(flat[:12, canonical])
            char = 'PNBRQKpnbrqk'[pieces[0]] if len(pieces) else '-'
            result[square] = char if side == 'white' else char.swapcase()
    return ''.join(result)


def check_observation(tokens, stream, ply):
    features = stream['features'][ply]
    own = stream['side'] == 'white'
    view = view_from_private(features, stream['side'])
    previous = view_from_private(stream['features'][ply-1], stream['side']) if ply else None
    rank = 0 if own else 7
    base = FowBoard(None)
    base.turn = own
    for sq, char in enumerate(view):
        if char not in '?-' and char.isupper() == own:
            base.set_piece_at(sq, chess.Piece.from_symbol(char))
    base.castling_rights = sum(chess.BB_SQUARES[chess.square(file, rank)]
        for channel, file in ((19, 0), (20, 7)) if features[channel, 0, 0])
    base.ep_square = infer_en_passant(previous, view, own)
    for row in tokens:
        board = base.copy(stack=False)
        for canonical, token in enumerate(row):
            if token:
                square = canonical if own else canonical ^ 56
                assert board.piece_at(square) is None
                board.set_piece_at(square, chess.Piece(int(token), not own))
        assert observation(board, own) == view
    return len(tokens)


def context_indices(stream):
    indices = [i for i, t in enumerate(stream['decisions']) if t >= 24 and (~stream['features'][t, 12]).any()]
    if not indices:
        return []
    n = len(indices)
    return sorted({indices[k] for k in (0, n//3, 2*n//3, n-1)})


@torch.no_grad()
def draw(model, stream, index, conditioned, seed):
    ply = int(stream['decisions'][index])
    feature = torch.tensor(stream['features'][:ply+1], dtype=torch.float32)[:, None]
    h, z = model.sequence(feature)
    constraint = Constraints.from_private(feature[-1].expand(64, -1, -1, -1), [int(stream['enemy_totals'][ply])] * 64)
    tokens, _ = model.sample(h[-1].expand(64, -1), z[-1].expand(64, -1, -1), constraint,
                            conditioned=conditioned, generator=torch.Generator().manual_seed(seed))
    result = tokens.numpy()
    check_observation(result, stream, ply)
    return result


def sampling(model, games, conditioned, seed):
    rows = []
    latency_contexts = []
    context_number = 0
    for game in games:
        sides = []
        for stream in game['streams']:
            examples = []
            for index in context_indices(stream):
                ply = int(stream['decisions'][index])
                # The draw completes with private inputs before targets are read.
                tokens = draw(model, stream, index, conditioned, seed + context_number)
                context_number += 1
                target = stream['targets'][index]
                hidden = ~stream['features'][ply, 12].reshape(64)
                occupied = hidden & (target > 0)
                recent = hidden & stream['features'][max(0, ply-4):ply, 6:12].any((0, 1)).reshape(64)
                probs = (tokens[:, :, None] == np.arange(7)[None, None]).mean(0)
                error = ((probs - np.eye(7)[target])**2).sum(1)
                values = {key: float(error[mask].mean()) if mask.any() else None
                          for key, mask in (('all', hidden), ('occupied', occupied), ('recent', recent))}
                king = hidden & (target == 6)
                values['kingProbability'] = float(probs[king, 6].mean()) if king.any() else None
                examples.append(dict(index=index, ply=ply, values=values, proposalCount=64,
                                     currentObservationPassed=True, histogram=(probs*64).astype(int).tolist()))
                latency_contexts.append((ply, game['id'], stream['side'], stream, index))
            sides.append(dict(side=stream['side'], examples=examples))
        aggregate = {}
        for key in ('all', 'occupied', 'recent', 'kingProbability'):
            means = []
            for side in sides:
                values = [x['values'][key] for x in side['examples'] if x['values'][key] is not None]
                if values:
                    means.append(float(np.mean(values)))
            aggregate[key] = float(np.mean(means)) if means else None
        rows.append(dict(id=game['id'], group=game['group'], values=aggregate, streams=sides))
    return rows, sorted(latency_contexts, key=lambda x: (-x[0], x[1], x[2]))[:32]


def evaluate(plan, arm, seed, output):
    setup()
    folder = ROOT / plan['output']
    selected = read(folder / 'selected-before-test.json')
    key = f'{arm}-{seed}'
    chosen = selected[key]
    assert sha(ROOT / chosen['checkpoint']) == chosen['sha256']
    checkpoint = torch.load(ROOT / chosen['checkpoint'], map_location='cpu', weights_only=True)
    assert (checkpoint['arm'], checkpoint['seed'], checkpoint['epoch']) == (arm, seed, chosen['epoch'])
    model = JointBelief().eval()
    model.load_state_dict(checkpoint['state'])
    games, opened = load_games(folder, {'test'})
    start = time.monotonic()
    predictions = predict(model, games, 'cpu', arm == 'joint')
    save(output / 'test-likelihoods.json', predictions)
    samples, contexts = sampling(model, games, arm == 'joint', plan['evaluation']['samplingSeed'])
    save(output / 'test-samples.json', samples)
    timings = []
    for _, _, _, stream, index in contexts:
        draw(model, stream, index, arm == 'joint', plan['evaluation']['samplingSeed'])
    for repetition in range(3):
        for _, game, side, stream, index in contexts:
            before = time.perf_counter()
            draw(model, stream, index, arm == 'joint', plan['evaluation']['samplingSeed'] + repetition)
            timings.append(dict(game=game, side=side, ply=int(stream['decisions'][index]), seconds=time.perf_counter()-before))
    assert len(contexts) == 32
    save(output / 'result.json', dict(arm=arm, seed=seed, selected=chosen, games=len(games),
        postNll=metric(predictions), sampledContexts=sum(len(s['examples']) for r in samples for s in r['streams']),
        openedDataFiles=opened, seconds=time.monotonic()-start, latency=timings,
        latencyP95Seconds=float(np.percentile([r['seconds'] for r in timings], 95)),
        latencyIncludes='Full private-prefix encoding, constraints,64draws,official current-observation audit',
        strengthEvidence=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--arm', required=True)
    parser.add_argument('--seed', type=int, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    evaluate(read(args.plan), args.arm, args.seed, args.output)
