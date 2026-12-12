"""Fixed-game mechanics and efficiency diagnostic, not a playing bot."""
import argparse
from collections import defaultdict
import itertools
import json
import math
from pathlib import Path
import random
import resource
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.sampled_solver.finite import Game, Solver, increments
from research.sampled_solver import kuhn


def save(p, x):
    with p.open('x') as f:
        json.dump(x, f, indent=2); f.write('\n')


def independent_deltas(game, profile):
    """Leaf-path enumeration, independent of recursive value backups."""
    action = {i: [0.] * len(k) for i, (_, k) in game.infos.items()}
    average = {i: [0.] * len(k) for i, (_, k) in game.infos.items()}
    def walk(n, path, chance):
        row = game.nodes[n]
        if row['children']:
            info = str(row['info']); owner = row['owner']; p = profile[info]
            own = math.prod(s for _, o, _, s in path if o == owner)
            for j, s in enumerate(p):
                average[info][j] += own * s
                walk(row['children'][j], path + [(info, owner, j, s)], chance)
        else:
            for at, (info, owner, a, _) in enumerate(path):
                cf = chance * math.prod(s for _, o, _, s in path[:at] if o != owner)
                tail = math.prod(s for _, _, _, s in path[at+1:])
                action[info][a] += cf * tail * row['whiteValue'] * (1 if owner else -1)
    for w, n in zip(game.weights, game.roots):
        walk(n, [], w)
    regret = {}
    for i, values in action.items():
        baseline = math.fsum(p * v for p, v in zip(profile[i], values))
        regret[i] = [v - baseline for v in values]
    return regret, average


def distance(a, b):
    errors = []
    for i in set(a) | set(b):
        length = len(a[i] if i in a else b[i])
        errors.extend(abs(x-y) for x, y in zip(a.get(i, [0.] * length), b.get(i, [0.] * length)))
    return max(errors, default=0.)


def arithmetic(game, seed, include_saved):
    rng = random.Random(seed)
    profiles = [game.uniform(), {i: [float(j == 0) for j in range(len(keys))]
                                for i, (_, keys) in game.infos.items()}]
    if include_saved:
        profiles.append(game.saved_profile())
    p = {}
    for i, (_, keys) in game.infos.items():
        row = [rng.random() + .01 for _ in keys]; total = sum(row); p[i] = [x/total for x in row]
    profiles.append(p)
    errors = []
    q = [(i+1) / sum(range(1, len(game.roots)+1)) for i in range(len(game.roots))]
    for profile in profiles:
        dr, da, count = increments(game, profile)
        rr, ra = independent_deltas(game, profile)
        assert count == len(game.nodes)
        er = {}; ea = {}; visited = 0
        for k, probability in enumerate(q):
            r, a, count = increments(game, profile, k, probability); visited += count
            assert count == game.root_sizes[k]
            for target, source in ((er, r), (ea, a)):
                for i, values in source.items():
                    row = target.setdefault(i, [0.] * len(values))
                    for j, v in enumerate(values): row[j] += probability * v
        assert visited == len(game.nodes)
        error = max(distance(dr, rr), distance(da, ra), distance(dr, er), distance(da, ea))
        assert error < 1e-9, error
        errors.append(error)
    return dict(passed=True,profiles=len(profiles),maxError=max(errors),
                independentLeafPathOracle=True,nonuniformSampling=True,exactVisitAccounting=True)


def brute_response(game, profile, side):
    infos = [i for i, (s, _) in game.infos.items() if s == side]
    best = -math.inf
    for actions in itertools.product(*[range(len(game.infos[i][1])) for i in infos]):
        p = dict(profile)
        for i, a in zip(infos, actions):
            p[i] = [float(j == a) for j in range(len(game.infos[i][1]))]
        best = max(best, game.value(p) * (1 if side else -1))
    return best


def train(game, seed, sampled, work, checkpoints):
    solver = Solver(game, seed, sampled); points = []; seconds = 0.
    for multiplier in checkpoints:
        started = time.perf_counter()
        while solver.visits < work * multiplier:
            solver.step()
        seconds += time.perf_counter() - started
        p = solver.average_profile(); audit_start = time.perf_counter()
        gap = game.gap(p); value = game.value(p)
        assert solver.visits < work * multiplier + max(game.root_sizes if sampled else [len(game.nodes)])
        points.append(dict(workTarget=work*multiplier,visits=solver.visits,iterations=solver.iterations,
                           solveSeconds=seconds,auditSeconds=time.perf_counter()-audit_start,
                           gap=gap,whiteValue=value))
    return dict(seed=seed,sampled=sampled,points=points,profile=p)


def contracts(plan, output):
    game = Game(kuhn.tree()); eq = kuhn.equilibrium(game)
    assert abs(game.value(eq) + 1/18) < 1e-12
    assert game.gap(eq) < 1e-12
    for p in (eq, game.uniform()):
        for side in (True, False):
            actual, _ = game.best_response(p, side)
            assert abs(actual - brute_response(game, p, side)) < 1e-12
    # Unequal chance and deliberately unequal sampling must not be conflated.
    unequal = Game(kuhn.tree(), list(range(1, 7)))
    audits = [arithmetic(game, plan['contractSeed'], False),
              arithmetic(unequal, plan['contractSeed']+1, False)]
    # A bad information partition must be rejected rather than assigned a gap.
    bad = kuhn.tree()
    for row in bad['nodes'].values():
        if row.get('owner') is True: row['info'] = 'forgets-own-action'
    try:
        Game(bad)
    except ValueError as e:
        assert 'recall' in str(e)
    else:
        raise AssertionError('Imperfect recall accepted')
    runs = [train(game, plan['contractSeed'], False, len(game.nodes), [plan['kuhnPasses']])]
    runs += [train(game, seed, True, len(game.nodes), [plan['kuhnPasses']]) for seed in plan['toySeeds']]
    passed = all(r['points'][-1]['gap'] <= plan['maxKuhnGap'] and
                 abs(r['points'][-1]['whiteValue']+1/18) <= plan['maxKuhnValueError'] for r in runs)
    result = dict(passed=passed,knownEquilibriumValue=-1/18,exactBestResponseBruteForce=True,
                  imperfectRecallRejected=True,arithmetic=audits,runs=runs)
    save(output/'result.json', result)
    assert passed, 'Kuhn convergence gate failed'


def case(plan, index, output):
    spec = plan['cases'][index]; raw = json.loads((ROOT/spec['tree']).read_text())
    # Uniform chance surrogate, not the original game's root gadget weights.
    game = Game(raw, [1.] * len(raw['roots']))
    audit = arithmetic(game, spec['seeds'][0], True)
    runs = [train(game, spec['seeds'][0], False, len(game.nodes), plan['passes'])]
    runs += [train(game, seed, True, len(game.nodes), plan['passes']) for seed in spec['seeds']]
    for i, r in enumerate(runs):
        save(output/f'profile-{i}.json', r.pop('profile'))
    result = dict(passed=True,index=index,arithmetic=audit,nodes=len(game.nodes),
                  roots=len(game.roots),rootSizes=game.root_sizes,informationSets=len(game.infos),
                  perfectRecall=True,uniformChanceSurrogate=True,originalGadgetQualified=False,
                  runs=runs,peakRssKiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    save(output/'result.json', result)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--plan', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True); ap.add_argument('--index', type=int)
    ap.add_argument('--contracts', action='store_true'); a = ap.parse_args()
    plan = json.loads(a.plan.read_text()); a.output.mkdir(parents=True, exist_ok=True)
    resource.setrlimit(resource.RLIMIT_AS, (plan['resources']['workerMemoryGiB']*1024**3,)*2)
    if a.contracts: contracts(plan, a.output)
    else: case(plan, a.index, a.output)


if __name__ == '__main__': main()
