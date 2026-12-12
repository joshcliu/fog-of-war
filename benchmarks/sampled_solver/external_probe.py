"""External-sampling arithmetic, convergence and matched-budget diagnostic."""
import argparse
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
from research.sampled_solver.finite import Game
from research.sampled_solver.external import AlternatingSolver, dense_deltas, sampled_deltas
from research.sampled_solver import kuhn
from benchmarks.sampled_solver.probe import brute_response, distance, save


def hidden_actions_tree():
    """Opponent information set repeats inside a root, across hidden own actions."""
    nodes = {}
    def build(world, actions):
        n = len(nodes)
        nodes[n] = {}
        if len(actions) == 3:
            a, b, c = actions
            value = (1 if a == b else -1) + .3 * (1 if c == world else -1)
            nodes[n] = dict(children=[], whiteValue=value)
        else:
            owner = len(actions) != 1
            info = ('W:start' if not actions else 'B:hidden' if len(actions) == 1
                    else f'W:after-own-{actions[0]}')
            children = [build(world, actions + [a]) for a in range(2)]
            nodes[n] = dict(owner=owner, info=info, keys=['0', '1'], children=children,
                            probabilities=[.5, .5])
        return n
    roots = [build(w, []) for w in range(2)]
    return dict(nodes=nodes, roots=roots, weights=[.3, .7])


def path_oracle(game, profile, side):
    """Independent terminal-path enumeration, no recursive value backup."""
    action = {i: [0.] * len(k) for i, (o, k) in game.infos.items() if o == side}
    average = {i: [0.] * len(k) for i, (o, k) in game.infos.items() if o != side}
    def walk(n, path, chance):
        row = game.nodes[n]
        if row['children']:
            info = str(row['info'])
            owner = row['owner']
            p = profile[info]
            if owner != side:
                own = math.prod(s for _, o, _, s in path if o == owner)
                for a, s in enumerate(p):
                    average[info][a] += chance * own * s
            for a, s in enumerate(p):
                walk(row['children'][a], path + [(info, owner, a, s)], chance)
        else:
            for at, (info, owner, a, _) in enumerate(path):
                if owner != side:
                    continue
                cf = chance * math.prod(s for _, o, _, s in path[:at] if o != side)
                tail = math.prod(s for _, _, _, s in path[at + 1:])
                action[info][a] += cf * tail * row['whiteValue'] * (1 if side else -1)
    for w, n in zip(game.weights, game.roots):
        walk(n, [], w)
    regret = {}
    for i, values in action.items():
        baseline = math.fsum(s * v for s, v in zip(profile[i], values))
        regret[i] = [v - baseline for v in values]
    return regret, average


def exact_sampled_expectation(game, profile, side):
    infos = [i for i, (s, _) in game.infos.items() if s != side]
    options = [[a for a, p in enumerate(profile[i]) if p > 0] for i in infos]
    q = [(k + 1) / sum(range(1, len(game.roots) + 1)) for k in range(len(game.roots))]
    er, ea = {}, {}
    probability_sum = 0.
    blocks = 0
    for actions in itertools.product(*options):
        pure = dict(zip(infos, actions))
        prob = math.prod(profile[i][a] for i, a in pure.items())
        for k, chance in enumerate(q):
            dr, da, visits = sampled_deltas(game, profile, side, k, chance, pure=pure)
            def count(n):
                row = game.nodes[n]
                if not row['children']:
                    return 1
                children = row['children'] if row['owner'] == side else [row['children'][pure[str(row['info'])]]]
                return 1 + sum(count(c) for c in children)
            assert count(game.roots[k]) == visits
            mass = prob * chance
            probability_sum += mass
            blocks += 1
            for target, source in ((er, dr), (ea, da)):
                for i, values in source.items():
                    row = target.setdefault(i, [0.] * len(values))
                    for a, v in enumerate(values):
                        row[a] += mass * v
    assert abs(probability_sum - 1) < 1e-10
    return er, ea, blocks


def arithmetic(game, seed, exhaustive=False, saved=False):
    rng = random.Random(seed)
    profiles = [game.uniform(), {i: [float(a == 0) for a in range(len(keys))]
                                for i, (_, keys) in game.infos.items()}]
    p = {}
    for i, (_, keys) in game.infos.items():
        row = [rng.random() + .01 for _ in keys]
        p[i] = [v / sum(row) for v in row]
    profiles.append(p)
    if saved:
        profiles.append(game.saved_profile())
    errors = []
    blocks = 0
    for profile in profiles:
        for side in (True, False):
            dr, da, visits = dense_deltas(game, profile, side)
            rr, ra = path_oracle(game, profile, side)
            assert visits == len(game.nodes)
            errors.extend([distance(dr, rr), distance(da, ra)])
            if exhaustive:
                er, ea, n = exact_sampled_expectation(game, profile, side)
                errors.extend([distance(er, rr), distance(ea, ra)])
                blocks += n
    assert max(errors) < 1e-9
    return dict(passed=True, maxError=max(errors), profiles=len(profiles),
                exhaustiveBlocks=blocks, independentPathOracle=True,
                nonuniformRootSampling=exhaustive, exactVisitAccounting=exhaustive)


def train(game, seed, sampled, mode, checkpoints):
    solver = AlternatingSolver(game, seed, sampled)
    points = []
    seconds = 0.
    last_step = 0.
    for target in checkpoints:
        started = time.perf_counter()
        if mode == 'work':
            while solver.visits < target:
                before = time.perf_counter()
                solver.step()
                last_step = time.perf_counter() - before
        else:
            while seconds + time.perf_counter() - started < target:
                before = time.perf_counter()
                solver.step()
                last_step = time.perf_counter() - before
        seconds += time.perf_counter() - started
        audit_start = time.perf_counter()
        profile = solver.average_profile()
        gap, value = game.gap(profile), game.value(profile)
        assert solver.passes == [solver.iterations, solver.iterations]
        if mode == 'work':
            assert target <= solver.visits < target + 2 * max(game.root_sizes if sampled else [len(game.nodes)])
        else:
            assert seconds >= target
        points.append(dict(target=target, mode=mode, visits=solver.visits,
                           iterations=solver.iterations, playerPasses=solver.passes[:],
                           solveSeconds=seconds, lastStepSeconds=last_step,
                           gap=gap, whiteValue=value, auditSeconds=time.perf_counter()-audit_start))
    return dict(seed=seed, sampled=sampled, mode=mode, points=points, profile=profile)


def contracts(plan, output):
    games = [Game(kuhn.tree()), Game(kuhn.tree(), list(range(1, 7))), Game(hidden_actions_tree())]
    audits = [arithmetic(g, plan['contractSeed'] + i, exhaustive=True) for i, g in enumerate(games)]
    eq = kuhn.equilibrium(games[0])
    assert abs(games[0].value(eq) + 1/18) < 1e-12 and games[0].gap(eq) < 1e-12
    for g in (games[0], games[2]):
        for p in (g.uniform(), {i: [float(a == 0) for a in range(len(k))] for i, (_, k) in g.infos.items()}):
            for side in (True, False):
                assert abs(g.best_response(p, side)[0] - brute_response(g, p, side)) < 1e-12
    # Verify that a repeated opponent information set consumes a single draw.
    class CounterRng:
        def __init__(self): self.calls = 0
        def random(self): self.calls += 1; return .25
    rng = CounterRng()
    sampled_deltas(games[2], games[2].uniform(), True, 0, .3, rng)
    assert rng.calls == 1
    invalid = kuhn.tree()
    for row in invalid['nodes'].values():
        if row.get('owner') is True: row['info'] = 'forgets-own-action'
    try:
        Game(invalid)
    except ValueError as exc:
        assert 'recall' in str(exc)
    else:
        raise AssertionError('Invalid recall partition accepted')
    game = games[0]
    work = [len(game.nodes) * plan['kuhnPasses']]
    runs = [train(game, plan['contractSeed'], False, 'work', work)]
    runs += [train(game, seed, True, 'work', work) for seed in plan['toySeeds']]
    passed = all(r['points'][-1]['gap'] <= plan['maxKuhnGap'] and
                 abs(r['points'][-1]['whiteValue'] + 1/18) <= plan['maxKuhnValueError'] for r in runs)
    save(output/'result.json', dict(passed=passed, arithmetic=audits, runs=runs,
                                   sharedOpponentDrawVerified=True, imperfectRecallRejected=True,
                                   exactBestResponseBruteForce=True))
    assert passed, 'Convergence gate failed; no private-tree experiments'


def case(plan, index, output):
    spec = plan['cases'][index]
    raw = json.loads((ROOT/spec['tree']).read_text())
    game = Game(raw, [1.] * len(raw['roots']))
    audit = arithmetic(game, spec['seeds'][0], saved=True)
    modes = ['work', 'time'] if index % 2 == 0 else ['time', 'work']
    runs = []
    for mode in modes:
        for j, seed in enumerate(spec['seeds']):
            order = [False, True] if (index + j) % 2 == 0 else [True, False]
            for sampled in order:
                checkpoints = [len(game.nodes) * n for n in plan['workPasses']] if mode == 'work' else plan['seconds']
                run = train(game, seed, sampled, mode, checkpoints)
                label = f'{mode}-{j}-' + ('sampled' if sampled else 'dense')
                profile_path = f'{label}.json'
                save(output/profile_path, run.pop('profile'))
                run['profile'] = profile_path
                run['pair'] = j
                run['sequence'] = len(runs)
                runs.append(run)
                save(output/f'{label}-metrics.json', run)
    save(output/'result.json', dict(passed=True, index=index, arithmetic=audit, nodes=len(game.nodes),
                                   roots=len(game.roots), rootSizes=game.root_sizes,
                                   informationSets=len(game.infos), perfectRecall=True,
                                   uniformChanceSurrogate=True, runs=runs,
                                   peakRssKiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--plan', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--index', type=int)
    ap.add_argument('--contracts', action='store_true')
    a = ap.parse_args()
    plan = json.loads(a.plan.read_text())
    resource.setrlimit(resource.RLIMIT_AS, (plan['resources']['workerMemoryGiB'] * 1024**3,) * 2)
    if a.contracts: contracts(plan, a.output)
    else: case(plan, a.index, a.output)


if __name__ == '__main__': main()
