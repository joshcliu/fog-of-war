"""Register fresh four-ply positions and matched private-search forks."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import random

import chess
from benchmarks.v7_target_points.register_games import opening_lines, position, SOURCE, PLANS, ROOT

JOB = 'sketch5-v7-top-four-forks-2026-11-27-v1'
HERE = Path(__file__).resolve().parent


def openings():
    used = set()
    for p in [*PLANS.glob('*.json'), ROOT / 'benchmarks/v7_belief_tail/match-200-protocol.json']:
        if p.stem != JOB:
            used.update(opening_lines(json.loads(p.read_bytes())))
    positions = set()
    for line in sorted(used):
        b = chess.Board()
        try:
            for move in line:
                b.push_uci(move)
        except ValueError:
            continue
        positions.add(position(b))
    rng = random.Random(3897131717)
    seen_pairs = set()
    starts = []
    for _ in range(30000):
        b = chess.Board()
        line = []
        for _ in range(4):
            moves = sorted(m.uci() for m in b.legal_moves if not b.is_capture(m) and not b.gives_check(m)
                           and b.piece_type_at(m.from_square) in (chess.PAWN, chess.KNIGHT, chess.BISHOP))
            move = rng.choice(moves)
            line.append(move)
            b.push_uci(move)
        pair = tuple(line[:2])
        final = position(b)
        if pair in seen_pairs or final in positions or tuple(line) in used:
            continue
        positions.add(final)
        seen_pairs.add(pair)
        starts.append(line)
        if len(starts) == 100:
            return starts
    raise RuntimeError('Insufficient fresh four-ply positions')


def register():
    path = PLANS / (JOB + '.json')
    if path.exists():
        raise FileExistsError(path)
    old = json.loads(SOURCE.read_bytes())
    p = {k: old[k] for k in ('clock', 'frozenExperiment', 'stockfish', 'modelPython', 'release', 'example',
                             'hashes', 'remoteHashes', 'resources', 'baseLaboratory')}
    for file in [SOURCE, Path(__file__), HERE/'top_four.py', HERE/'register_games.py', HERE/'archive_forks.py',
                 HERE/'archive_fork_scores.py', HERE/'analyze.py', ROOT/'benchmarks/v7_shadow_reply/menu_support.hpp']:
        p['hashes'][str(file.resolve().relative_to(ROOT))] = hashlib.sha256(file.read_bytes()).hexdigest()
    starts = openings()
    turns = [t for t in (5, 9, 13, 17) for _ in range(25)]
    random.Random(3897131718).shuffle(turns)
    origins = []
    for block, (line, turn) in enumerate(zip(starts, turns, strict=True)):
        for side in (0, 1):
            i = len(origins)
            origins.append(dict(index=i, block=block, side=side, opening=line, turn=turn, seed=3897130001 + 8*i,
                                proposalSeed=3897210001 + i, futureSeed=3897290001 + 8*i))
    assert Counter(o['turn'] for o in origins) == {t: 50 for t in (5, 9, 13, 17)}
    p.update(id=JOB, output='results/'+JOB, runner='benchmarks/v7_target_points/top_four.py',
             qualificationSeed=3897360001, bootstrapSeed=3897331911, minimumEligible=160, origins=origins,
             resources=dict(p['resources'], maximumWorkers=40),
             objective='Test one decision per seat against submitted v7, holding its search, private histories, clocks and future random streams fixed. The primary contrast is weighted versus uniform. Both are also paired against the action v7 actually chose.',
             field='100 distinct four-ply prescribed quiet openings with final positions different from all legal four-ply prefixes found in earlier registration files. First White/Black move pairs are distinct in this panel and may recur across studies. Both seats, 180+2. Own turns 5, 9, 13 and 17 each receive 25 openings.',
             policy='Rank all legal moves by the acting search’s cached child value averaged over the positive-weight roots attached to its current information set. The native action is eligible. Break exact value ties by seeded permutation independently of the draw. Use up to four moves. Assign uniform probabilities 1/k or normalize 1+value on the same list. If all weights are zero use uniform. Apply one shared uniform quantile per decision. Save assignments before outcomes. The referee adjudicates immediate king captures before asking for a move.',
             branches='Play all distinct top-four moves plus the native action if outside that set, one continuation seed per origin, with seeded branch order and both players using ordinary v7 thereafter. Maximum 1000 terminal games. Credit repeated moves from the same physical game. Keep identical cloned control/worker state, next randomness and post-decision clocks. Feature extraction is outside the common fork clock. Finish unavailable decisions once under native and credit the result to all arms. Keep prefix endings, clock failures and all completed branches.',
             analysis='Publish actual preassigned draws (points/WDL/colors) and probability-weighted terminal points summing every available branch at the frozen policy probabilities, averaging over draw luck exactly for the realized branch outcomes. The latter is primary. Bootstrap 10000 whole two-color openings with a percentile 95% interval for every paired contrast. Report intervention coverage, native outside four, actual uniform/weighted disagreements, and operational failures. Intervals are per contrast. No interim selection, default change or promotion.',
             gate='All 200 origins closed with at least 160 usable menus, no counted forfeits, no worker or integrity failures. A positive primary lower bound supports the value weighting. Each policy requires a positive lower bound over native to merit independently registered whole-game testing at real selection cost. Preserve frozen v7.')
    with path.open('x') as f:
        json.dump(p, f, indent=2)
        f.write('\n')
    print(path)


if __name__ == '__main__':
    register()
