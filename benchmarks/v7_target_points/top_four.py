"""Compare three one-decision commit rules from an identical private v7 search."""
from collections import Counter
from contextlib import ExitStack
import math
from pathlib import Path
import random
import sys
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v7_target_points import archive_forks as archive

parent, field, live, forks, shared = archive.parent, archive.field, archive.live, archive.forks, archive.shared
ARMS = ('native', 'uniform', 'weighted')
COMPARISONS = (('weighted', 'uniform'), ('uniform', 'native'), ('weighted', 'native'))
TERMINAL = {'1-0', '0-1', '1/2-1/2'}


def choose(menu, native, seed):
    if not menu or native not in menu:
        raise ValueError("Missing native action in private search menu")
    values = {move: row[1] for move, row in menu.items()}
    if not all(math.isfinite(v) and -1.00000001 <= v <= 1.00000001 for v in values.values()):
        raise ValueError("Invalid signed child value")
    order = sorted(values)
    random.Random(f'top-four-ties-{seed}').shuffle(order)
    top = sorted(order, key=values.get, reverse=True)[:4]
    uniform = [1 / len(top)] * len(top)
    mass = [max(0., 1 + values[m]) for m in top]
    total = sum(mass)
    weighted = [x / total for x in mass] if total else uniform.copy()
    u = random.Random(seed).random()

    def draw(probabilities):
        cumulative = 0.
        for m, probability in zip(top, probabilities, strict=True):
            cumulative += probability
            if u < cumulative:
                return m
        return top[-1]  # absorb floating-point error in the unit sum

    return dict(top=top, values=values, uniform=uniform, weighted=weighted, draw=u,
                moves=dict(native=native, uniform=draw(uniform), weighted=draw(weighted)))


def common_outcome(game, seats, decision, dest):
    outcome = live.commit(game, decision) or live.play(game, seats)
    live.log_game(dest, 'common', game, outcome)
    return outcome


def collect(plan, origin, dest):
    g = live.Game()
    row = dict(index=origin['index'], block=origin['block'], side=origin['side'], turn=origin['turn'])
    with ExitStack() as scope:
        seats = field.seats_for(plan, origin, scope)
        end = None
        for ply in range(2 * (origin['turn'] - 1) + origin['side']):
            end = live.end(g) or field.prefix_move(g, seats, origin['opening'][ply] if ply < 4 else None)
            if end:
                break
        end = end or live.end(g)
        live.log_game(dest, 'prefix', g, end or dict(result='*', reason='scheduled decision'))
        if end:
            return row | dict(reason='prefix ended', common=end)
        decision, end = live.decide(g, seats)
        if end:
            return row | dict(reason='decision ended', common=end)
        assert g.seat == origin['side'] and decision['decision'] == origin['turn']
        shared.save(dest / 'decision.json', decision)
        available = decision['decisionSource'] == 'search' and all(s.context is not None for s in seats)
        menu = archive.menu(dict(game=g, seats=seats)) if available else None
        if not menu:
            return row | dict(reason='no supported private search or snapshot', common=common_outcome(g, seats, decision, dest))
        choice = choose(menu, decision['move'], origin['proposalSeed'])
        clocks = g.clocks.copy()
        clocks[g.seat] += plan['clock'][1]
        branches = sorted(set(choice['top']) | {decision['move']})
        seed = origin['futureSeed']
        random.Random(f'top-four-order-{seed}').shuffle(branches)
        shared.save(dest / 'choice-before-outcome.json', dict(**choice, menu=menu, seed=seed,
                                                             order=branches, clocks=clocks))
        reference = None
        outcomes = {}
        for move in branches:
            tail = forks.continuation(g, seats, dict(postDecisionClocks=clocks), move, seed, dest, move, False)
            assert tail['postDecisionClocks'] == clocks and tail['outcome']['result'] in TERMINAL
            key = (tail['probes'], field.base.signature(tail['snapshot']))
            if reference is None:
                reference = key
            assert key == reference
            shared.save(dest / (move + '-fork.json'), tail)
            outcomes[move] = tail['outcome']
        return row | dict(choice=choice, outcomes=outcomes)


def score(row):
    side = row['side']
    if 'common' in row:
        assert row['common']['result'] in TERMINAL
        point = field.base.points(row['common'], side)
        return dict.fromkeys(ARMS, point), dict.fromkeys(ARMS, point)
    choice = row['choice']
    points = {m: field.base.points(o, side) for m, o in row['outcomes'].items()}
    actual = {a: points[m] for a, m in choice['moves'].items()}
    expected = dict(native=actual['native'])
    for arm in ('uniform', 'weighted'):
        expected[arm] = sum(p * points[m] for p, m in zip(choice[arm], choice['top'], strict=True))
    return actual, expected


def summarize(rows, plan):
    out = ROOT / plan['output']
    assert all(shared.sha(out / n) == h for n, h in forks.read(out / 'build.json').items())
    assert sorted(r['index'] for r in rows) == list(range(len(plan['origins'])))
    rows = sorted(rows, key=lambda x: (x['block'], x['side']))
    groups = [(r['block'], r['side']) for r in rows]
    assert groups == [(i, s) for i in range(len(rows) // 2) for s in (0, 1)]
    failures = []
    for r in rows:
        for move, outcome in r.get('outcomes', {'common': r.get('common')}).items():
            assert outcome['result'] in TERMINAL
            if outcome.get('failedSide') is not None:
                failures.append(dict(index=r['index'], move=move, outcome=outcome))
    scores = [score(r) for r in rows]
    n = len(rows) // 2
    sample = np.random.default_rng(plan['bootstrapSeed']).integers(n, size=(10000, n))
    graded = {}
    for method, label in enumerate(('sampled', 'probabilityWeighted')):
        totals = {}
        matrix = {}
        for arm in ARMS:
            values = np.array([s[method][arm] for s in scores]).reshape(n, 2)
            matrix[arm] = values
            totals[arm] = dict(points=float(values.sum()), white=float(values[:, 0].sum()),
                               black=float(values[:, 1].sum()))
            if method == 0:
                totals[arm].update(wins=int((values == 1).sum()), draws=int((values == .5).sum()),
                                   losses=int((values == 0).sum()))
        contrasts = {}
        for a, b in COMPARISONS:
            delta = (matrix[a] - matrix[b]).mean(axis=1)
            bound = np.quantile(delta[sample].mean(axis=1), [.025, .975])
            contrasts[f'{a}-{b}'] = dict(pointsPerGame=float(delta.mean()), openingPaired95=bound.tolist())
        graded[label] = dict(arms=totals, differences=contrasts)
    cases = [r for r in rows if 'choice' in r]
    diffs = graded['probabilityWeighted']['differences']
    clean = not failures and len(cases) >= plan['minimumEligible']
    return dict(scheduled=len(rows), eligible=len(cases), uniqueTerminalGames=sum(len(r.get('outcomes', {0: 0})) for r in rows),
                commonReasons=dict(Counter(r['reason'] for r in rows if 'common' in r)),
                drawsDisagree=sum(r['choice']['moves']['uniform'] != r['choice']['moves']['weighted'] for r in cases),
                nativeOutsideFour=sum(r['choice']['moves']['native'] not in r['choice']['top'] for r in cases),
                forfeitBranches=failures, **graded,
                weightedBeatsUniform=bool(clean and diffs['weighted-uniform']['openingPaired95'][0] > 0),
                earnsIndependentWholeGames={a: bool(clean and diffs[f'{a}-native']['openingPaired95'][0] > 0)
                                           for a in ('uniform', 'weighted')})


def qualify(plan, dest):
    def read(seat):
        return field.read_finished(seat.workers[0], 'LABARCHIVEPOINTS')['menu']
    with patch.object(parent, 'menu', read):
        result = parent.qualify(plan, dest)
    for side in (0, 1):
        with ExitStack() as scope:
            g = live.Game()
            o = next(o for o in plan['origins'] if o['side'] == side)
            seats = field.seats_for(plan, o, scope, rounds=4)
            for ply in range(4 + side):
                assert not field.prefix_move(g, seats, o['opening'][ply] if ply < 4 else None)
            decision, end = live.decide(g, seats)
            assert not end and g.seat == side and decision['decisionSource'] == 'search'
            prices = archive.menu(dict(game=g, seats=seats))
            assert prices
            choice = choose(prices, decision['move'], o['proposalSeed'])
            assert choice == choose(archive.menu(dict(game=g, seats=seats)), decision['move'], o['proposalSeed'])
            assert all(abs(sum(choice[a])-1) < 1e-12 for a in ('uniform', 'weighted'))
    return result | dict(bothSeatTopFour=True)


if __name__ == '__main__':
    path = Path(sys.argv[1]).resolve()
    plan = forks.read(path)
    out = ROOT / plan['output']
    if len(sys.argv) == 2:
        with (forks.compute_slot(plan['id']), patch.object(parent.batch, '__file__', __file__),
              patch.object(parent.batch.method, 'build', archive.build), patch.object(parent.batch, 'summarize', summarize),
              patch.object(shared.bounded, 'run_logged', field.lanes.run_logged)):
            parent.batch.run(plan, path, out)
    else:
        field.base.parent.configure(plan)
        stage, index = sys.argv[2], int(sys.argv[3])
        dest = out / stage / str(index)
        receipt = qualify(plan, dest) if stage == 'qualification' else collect(plan, plan['origins'][index], dest)
        shared.save(dest / 'receipt.json', receipt)
