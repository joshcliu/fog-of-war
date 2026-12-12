"""Independent importance accounting using the official Python rules."""
from collections import defaultdict
import math
from referee import FowBoard, fow_moves, observation
from benchmarks.weighted_belief import reference as ref


def choices(fen, repetition, event, side, model, odds, head, remaining=None):
    board = FowBoard(fen); reps = ref.decode(repetition)
    if (board.turn == side) != bool(event['own']) or not ref.alive(board, reps):
        return {}, 0.
    menu = sorted(fow_moves(board), key=lambda m: m.uci())
    if board.turn == side:
        menu = [m for m in menu if m.uci() == event['own']]; probabilities = [1.] * len(menu)
    else: probabilities = ref.probabilities(board, menu, model, odds, head)
    denominator = 1.
    if remaining is not None:
        assert set(remaining) <= {m.uci() for m in menu}
        denominator = math.fsum(p for m, p in zip(menu, probabilities) if m.uci() in remaining)
        assert denominator > 0
    out = {}
    for move, p in zip(menu, probabilities):
        if remaining is not None and move.uci() not in remaining: continue
        child = board.copy(stack=False); child.push(move); history = dict(reps)
        if child.halfmove_clock == 0 or child.clean_castling_rights() != board.clean_castling_rights(): history = {}
        key = ref.canonical(child, False); history[key] = history.get(key, 0) + 1
        if observation(child, side) != event['view'] or (event['continued'] and not ref.alive(child, history)): continue
        out[move.uci()] = (ref.canonical(child), ref.encode(history), p / denominator)
    return out, math.fsum(v[2] for v in out.values())


def expected_partition(parts, case, model, odds, head):
    total = defaultdict(float)
    for part in parts:
        d = part['depth']; table = {(part['fen'], part['repetitions']): part['mass']}
        if part['kind'] == 0: assert d == len(case['events'])
        else:
            opts, _ = choices(part['fen'], part['repetitions'], case['events'][d], case['side'], model, odds, head,
                              part['remaining'] if part['kind'] == 2 else None)
            table = defaultdict(float)
            for fen, reps, p in opts.values(): table[fen, reps] += part['mass'] * p
            d += 1
        for event in case['events'][d:]: table = ref.step(table, event, case['side'], model, odds, head)
        for key, value in table.items(): total[key] += value
    return dict(total)


def verify_trial(row, parts, case, model, odds, head, cache=None):
    part = parts[row['origin']]; d = part['depth']; fen, reps = part['fen'], part['repetitions']
    assert row['originDepth'] == d
    upper = math.fsum(p['mass'] for p in parts)
    assert math.isclose(row['upper'], upper, rel_tol=1e-10)
    factors = []; weight = upper; actions = list(row['actions']); index = 0
    for event in case['events'][d:]:
        remaining = part['remaining'] if index == 0 and part['kind'] == 2 else None
        key = (fen, reps, d + index, tuple(remaining) if remaining is not None else None)
        if cache is not None and key in cache: opts, z = cache[key]
        else:
            opts, z = choices(fen, reps, event, case['side'], model, odds, head, remaining)
            if cache is not None: cache[key] = (opts, z)
        factors.append(z); weight *= z
        if not opts: break
        assert index < len(actions) and actions[index] in opts
        fen, reps, _ = opts[actions[index]]; index += 1
    assert index == len(actions)
    assert row['depth'] == d + index and (row['fen'], row['repetitions']) == (fen, reps)
    assert len(factors) == len(row['factors'])
    for a, b in zip(factors, row['factors']): assert math.isclose(a, b, rel_tol=1e-10, abs_tol=1e-14), (a, b)
    assert abs(weight-row['weight']) <= 1e-10 * max(upper, 1e-300), (weight, row['weight'])
    if row['weight'] > 0: assert row['depth'] == len(case['events'])
    return (fen, reps), weight
