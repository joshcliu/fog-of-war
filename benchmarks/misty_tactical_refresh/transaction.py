"""Small, engine-independent contracts for an optional depth-4 refresh.

These helpers never select a move. An integration must keep the prior completed
policy, collect one rectangular action-by-root batch, atomically update only
unexpanded leaves, and solve again before publishing a changed policy.
"""
from dataclasses import dataclass
import math


DEPTH = 4
MAX_ROOTS = 32
MAX_ACTIONS = 4
MAX_SECONDS = .5
SOLVE_RESERVE_SECONDS = .35
MIN_RESOLVE_ITERATIONS = 32


@dataclass(frozen=True)
class Score:
    depth: int
    kind: str
    value: int
    bounded: bool


def parse_score(line):
    """Do not confuse a requested depth, an aspiration bound, or a PV with proof.

    A caller must also consume bestmove before accepting this result. Exact
    mate scores are permitted only with the same achieved-depth requirement.
    """
    parts = line.split()
    if not parts or parts[0] != 'info':
        return None
    try:
        depth = int(parts[parts.index('depth') + 1])
        score = parts.index('score')
        kind, value = parts[score + 1], int(parts[score + 2])
        multipv = int(parts[parts.index('multipv') + 1]) if 'multipv' in parts else 1
    except (ValueError, IndexError):
        return None
    if kind not in ('cp', 'mate') or depth < 0 or multipv != 1:
        return None
    return Score(depth, kind, value, 'upperbound' in parts or 'lowerbound' in parts)


def usable_score(score):
    return score is not None and score.depth >= DEPTH and not score.bounded


def normalized(score, *, to_move, perspective, scale):
    if not usable_score(score) or not math.isfinite(scale) or scale <= 0:
        raise ValueError('A complete exact depth-4 score and positive scale are required')
    cp = score.value if score.kind == 'cp' else (10000 if score.value > 0 else -10000)
    return math.tanh((cp if to_move == perspective else -cp) / scale)


def cache_key(fen, perspective, *, scale, engine_identity):
    """Full FEN (including counters), depth and settings; never the depth-1 cache."""
    return ('tactical-refresh-v1', str(engine_identity), DEPTH, fen, bool(perspective), float(scale))


def refresh_deadline(now, search_deadline):
    remaining = search_deadline - now
    allowance = min(MAX_SECONDS, .2 * remaining, remaining - SOLVE_RESERVE_SECONDS)
    return None if allowance < .01 else now + allowance


def select_actions(probabilities, capture_values, eligible):
    """Two highest-policy eligible actions plus two overlooked captures.

    capture_values must average over the SAME complete current root sample;
    neither selection nor batching may condition on the referee position.
    Strings are canonical move keys. Ties are deterministic, not extra RNG.
    """
    eligible = set(eligible)
    if any(not math.isfinite(v) or v < 0 for v in probabilities.values()):
        raise ValueError('Invalid policy')
    if any(not math.isfinite(v) or v < 0 for v in capture_values.values()):
        raise ValueError('Invalid capture values')
    selected = sorted(eligible, key=lambda a: (-probabilities.get(a, 0.), a))[:2]
    captures = [a for a in eligible if capture_values.get(a, 0.) > 0 and a not in selected]
    selected += sorted(captures, key=lambda a: (-capture_values[a], a))[:2]
    return tuple(selected)


def stage_batch(cells, evaluate, check):
    """Stage every cell or nothing; return updates for ONE native atomic commit.

    Each row is one root, each cell (action, node_id, old_value, evaluation_key).
    No native object is touched here. Incomplete depth or a caller cancellation
    cannot leave a half-refreshed tree. Duplicate evaluation keys may share a
    score, but duplicate native leaves are a structural error.
    """
    if not 1 <= len(cells) <= MAX_ROOTS:
        raise ValueError('Invalid root batch')
    actions = tuple(cell[0] for cell in cells[0])
    if not 1 <= len(actions) <= MAX_ACTIONS or len(set(actions)) != len(actions):
        raise ValueError('Invalid action batch')
    seen = set()
    for row in cells:
        if tuple(cell[0] for cell in row) != actions:
            raise ValueError('Unequal root coverage across actions')
        for _, node, old, _ in row:
            if node in seen or not math.isfinite(old) or not -1 <= old <= 1:
                raise ValueError('Invalid or duplicate leaf')
            seen.add(node)
    staged, cache = [], {}
    for row in cells:
        for _, node, old, key in row:
            check()
            if key not in cache:
                cache[key] = evaluate(key)
            value = cache[key]
            if value is None:
                return None
            if not math.isfinite(value) or not -1 <= value <= 1:
                raise ValueError('Invalid leaf evaluation')
            staged.append((node, old, value))
    check()
    return tuple(staged)


def policy_ready(iterations, refreshed_after):
    return iterations >= refreshed_after + MIN_RESOLVE_ITERATIONS
