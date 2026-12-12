"""Read-only values and information-set best responses in a saved finite tree.

These values concern the existing sampled forest and its frozen leaf estimates.
They are neither full-game exploitability nor posterior-calibrated win rates.
"""
import hashlib
import itertools
import json
import math

from research.sampled_solver.finite import Game
from research.sampled_solver import kuhn
from benchmarks.misty_partial_refinement.analysis import snapshot


def fingerprint(engine, roots, side):
    tree = snapshot(engine, roots, [1.] * len(roots), side)
    state = {}
    for node in tree['nodes'].values():
        info = node['info']
        state[info] = {key: [engine.regret_get(info, key), engine.last_regret_get(info, key),
            engine.visit_count_get(info, key), engine.value_sum_get(info, key),
            engine.value_sq_sum_get(info, key), engine.last_strategy_get(info, key)]
            for key in node['keys']}
    return hashlib.sha256(json.dumps([tree, state], sort_keys=True).encode()).hexdigest()


def positive_tree(tree, weights):
    """Remove zero-chance occurrences only; retain their original information IDs."""
    assert len(weights) == len(tree['roots'])
    assert all(math.isfinite(w) and w >= 0. for w in weights)
    source = {int(k): v for k, v in tree['nodes'].items()}
    nodes = {}
    def visit(nid):
        n = source[nid]
        order = sorted(range(len(n['keys'])), key=lambda i: n['keys'][i])
        # Canonical action ordering is a permutation, never an information-set merge.
        nodes[nid] = dict(n, keys=[n['keys'][i] for i in order],
            children=[n['children'][i] for i in order],
            probabilities=[n['probabilities'][i] for i in order])
        for child in n['children']: visit(child)
    selected = [(r, w) for r, w in zip(tree['roots'], weights, strict=True) if w > 0.]
    if not selected: return None
    for root, _ in selected: visit(root)
    return dict(tree, nodes=nodes, roots=[r for r, _ in selected], weights=[w for _, w in selected])


def response_table(tree, weights, actions, native_rows):
    filtered = positive_tree(tree, weights)
    if filtered is None:
        return dict(available=False, reason='zero total world weight')
    game = Game(filtered)
    profile = game.saved_profile()
    side = tree['perspective']; sign = 1. if side else -1.
    root_infos = {str(game.nodes[r]['info']) for r in game.roots}
    assert len(root_infos) == 1, 'Actor roots must share one private information set'
    root_info = next(iter(root_infos))
    owner, keys = game.infos[root_info]
    assert owner == side and set(keys) == set(actions)
    total = math.fsum(weights)
    values = {}; differences = []
    for key in keys:
        forced = dict(profile)
        forced[root_info] = [float(k == key) for k in keys]
        current = sign * game.value(forced)
        native = math.fsum(w * row[key] for w, row in zip(weights, native_rows, strict=True)) / total
        differences.append(abs(native - current))
        assert abs(native - current) < 1e-9, (key, native, current)
        opponent, _ = game.best_response(forced, not side)
        robust = -opponent
        assert robust <= current + 1e-9, (key, robust, current)
        values[str(key)] = dict(current=current, opponentBestResponse=robust,
            responsePenalty=current-robust)
    opponent, _ = game.best_response(profile, not side)
    return dict(available=True, informationSets=len(game.infos), nodes=len(game.nodes),
        rootInformationSet=root_info, positiveWorlds=len(game.roots), weightMass=total,
        normalizedFiniteChance=True, currentPolicyValue=sign*game.value(profile),
        currentPolicyAgainstBestResponse=-opponent, finiteNashGap=game.gap(profile),
        values=values, maxIndependentNativeError=max(differences),
        actualResolveGadgetExploitability=False)


def analyse(tree, native, historical):
    rows = [dict(row) for row in native]
    actions = set(rows[0]); assert actions and all(set(r) == actions for r in rows)
    uniform = response_table(tree, [1.] * len(rows), actions, rows)
    weighted = response_table(tree, tree['weights'], actions, rows)
    assert all(math.isfinite(v) for v in historical.values())
    return dict(passed=True, uniform=uniform, lastPassWeights=weighted,
        historical=historical, rootActions=len(actions),
        fullGameStrengthEvidence=False, fixedFrontier=True, opponentUsesPrivateInformationSets=True)


def contracts():
    # An information-set BR must choose ONE response across indistinguishable
    # worlds. Per-world omniscience would return1 here; the legal answer is.5.
    nodes = {}; roots = []
    for world in range(2):
        root = 10*world; roots.append(root)
        nodes[root] = dict(info='root', owner=True, keys=[0], children=[root+1], probabilities=[1.], whiteValue=None)
        nodes[root+1] = dict(info='hidden-response', owner=False, keys=[1,2], children=[root+2,root+3],
            probabilities=[.5,.5], whiteValue=None)
        for index in range(2):
            nodes[root+2+index] = dict(info='leaf', owner=True, keys=[], children=[], probabilities=[],
                whiteValue=-float(index == world))
    tree = dict(nodes=nodes, roots=roots, weights=[1.,1.], perspective=True)
    table = response_table(tree, [1.,1.], {0}, [{0:-.5},{0:-.5}])
    assert abs(table['values']['0']['opponentBestResponse']+.5) < 1e-12
    assert positive_tree(tree, [0.,0.]) is None
    one = response_table(tree, [0.,1.], {0}, [{0:-.5},{0:-.5}])
    assert one['values']['0']['opponentBestResponse'] == -1.
    game = Game(kuhn.tree()); equilibrium = kuhn.equilibrium(game)
    assert abs(game.value(equilibrium)+1/18) < 1e-12 and game.gap(equilibrium) < 1e-12
    for policy in (equilibrium, game.uniform()):
        for side in (True,False):
            infos = [i for i, (owner, _) in game.infos.items() if owner == side]
            brute = -math.inf
            for choices in itertools.product(*[range(len(game.infos[i][1])) for i in infos]):
                candidate = dict(policy)
                for info, choice in zip(infos, choices, strict=True):
                    candidate[info] = [float(j == choice) for j in range(len(game.infos[info][1]))]
                brute = max(brute, game.value(candidate)*(1 if side else -1))
            assert abs(brute-game.best_response(policy,side)[0]) < 1e-12
    broken = kuhn.tree()
    for node in broken['nodes'].values():
        if node.get('owner') is True: node['info'] = 'forgets-own-action'
    try: Game(broken)
    except ValueError: pass
    else: raise AssertionError('Invalid information partition accepted')
    return dict(passed=True, bruteForceBestResponse=True, zeroWeightsExplicit=True,
        hiddenWorldsNotObserved=True, invalidPartitionRejected=True)
