"""Terminal-history oracle for grouped Resolve, independent of native recursion."""
import json
import math
from pathlib import Path
import random

from benchmarks.misty_counterfactual_repair.checks import Node, instantiate, policy, snapshot, close
from research.continual_search.forest import Forest
from research.continual_search.blueprint import boundary, Resolve


def terminal_regrets(roots, chance, pi, infos):
    contributions = {(i, a): [] for i, (_, keys) in infos.items() for a in keys}
    def leaves(node, path):
        if node.value is not None:
            yield path, node.value
        else:
            for a, child in node.children.items():
                yield from leaves(child, path + [(node.info, node.owner, a, pi[node.info][a])])
    for root, q in zip(roots, chance):
        for path, payoff in leaves(root, []):
            for j, (info, owner, action, _) in enumerate(path):
                terms = [p for _, who, _, p in path[:j] if who != owner]
                terms += [p for _, _, _, p in path[j+1:]]
                contributions[info, action].append(q * math.prod(terms) * (payoff if owner else -payoff))
    result = {}
    for info, (_, keys) in infos.items():
        cf = {a: math.fsum(contributions[info, a]) for a in keys}
        baseline = math.fsum(pi[info][a] * cf[a] for a in keys)
        result[info] = {a: cf[a] - baseline for a in keys}
    return result


def value(n, pi):
    return n.value if n.value is not None else math.fsum(pi[n.info][a] * value(c, pi) for a, c in n.children.items())


def core(side, world):
    # Worlds 0/1 share both players' information. Treating each world as its own
    # entrance decision would reveal hidden information to the opponent.
    sign = 1 if side else -1
    vals = ((1., -.7, -.2, .5), (-.6, .9, .8, -.3), (.2, -.4, .6, -.9))[world]
    def reply(a):
        return Node(not side, 2 + a + (10 if world == 2 else 0), {20: Node(value=sign * vals[2*a]), 21: Node(value=sign * vals[2*a+1])})
    return Node(side, 1, {10: reply(0), 11: reply(1)})


def gadget_checks(seed):
    rows = []
    for side in (True, False):
        for within in ((.2, .8), (.8, .2), (0., 1.)):
            for entrance in (0., .35, 1.):
                roots = [core(side, j) for j in range(3)]
                eng, ids, infos = instantiate(roots, seed + len(rows))
                groups = [dict(information='shared', roots=[0, 1], conditionalChance=list(within),
                               groupChance=.7, opponentExitValue=.15, supported=True),
                          dict(information='other', roots=[2], conditionalChance=[1.],
                               groupChance=.3, opponentExitValue=-.25, supported=True)]
                resolver = Resolve(dict(side=side, groups=groups), dict(enumerate(ids)))
                resolver.regrets['shared'] = [entrance, 1.-entrance]
                resolver.regrets['other'] = [1.-entrance, entrance]
                rng = random.Random(seed + len(rows))
                for i, (_, keys) in infos.items():
                    for a in keys:
                        eng.seed_regret(i, a, rng.random())
                full = []; full_infos = dict(infos); gid = {}; full_chance = []
                for gidx, group in enumerate(groups):
                    info = 100 + gidx; gid[group['information']] = info
                    full_infos[info] = (not side, [0, 1])
                    exit_white = group['opponentExitValue'] * (-1 if side else 1)
                    for r, q in zip(group['roots'], group['conditionalChance']):
                        full.append(Node(not side, info, {0: roots[r], 1: Node(value=exit_white)}))
                        full_chance.append(group['groupChance'] * q)
                errors = []
                for iteration in range(12):
                    pi = policy(eng, infos)
                    pi.update({gid[g]: dict(enumerate(p)) for g, p in resolver.probabilities().items()})
                    expected = terminal_regrets(full, full_chance, pi, full_infos)
                    before = snapshot(eng, infos)
                    updates = resolver.step(eng)
                    for i, (_, keys) in infos.items():
                        for a in keys:
                            actual = eng.last_regret_get(i, a); delta = expected[i][a]
                            close(actual, delta); close(eng.regret_get(i, a), max(0., before[str(i)][str(a)][0] + delta))
                            errors.append(abs(actual - delta))
                    for group in groups:
                        key = group['information']; info = gid[key]
                        follow = math.fsum(q * value(roots[r], pi) * (-1 if side else 1)
                                          for r, q in zip(group['roots'], group['conditionalChance']))
                        close(updates[key]['actionValues'][0], follow)
                        for a in (0, 1):
                            close(updates[key]['deltas'][a], expected[info][a])
                rows.append(dict(side=side, conditionalChance=list(within), initialEntrance=entrance,
                                 passes=12, maxError=max(errors)))
    # Invalid input/partition must not partially mutate either player's state.
    eng, ids, infos = instantiate([core(True, 0)], seed + 100)
    before = snapshot(eng, infos); rejected = 0
    bad = [([], [], []), (ids, [], [1.]), (ids, [-1.], [1.]), (ids, [1.], [1.1]),
           (ids, [float('nan')], [1.]), (ids, [1.], [float('nan')]),
           (ids, [float('inf')], [1.]), ([9999999], [1.], [1.]),
           (ids*2, [.5, .5], [1., 1.])]
    for roots, chance, entrance in bad:
        try:
            eng.equilibrium_pass_continual(roots, True, chance, entrance)
        except ValueError:
            rejected += 1
        else:
            raise AssertionError('Invalid root pass accepted')
        assert snapshot(eng, infos) == before
    inconsistent = eng.add_node(True, False, 0., 0., 1)
    leaf = eng.add_node(False, True, 0., 1., 999)
    eng.link_children(inconsistent, [99], [leaf])
    try:
        eng.equilibrium_pass_continual(ids + [inconsistent], True, [.5, .5], [1., 1.])
    except ValueError:
        rejected += 1
    else:
        raise AssertionError('Inconsistent shared actions accepted')
    assert snapshot(eng, infos) == before
    # Hand-calculated chance example: each root offers +/-1 but in opposite
    # orders. Unequal chance must influence BLACK's regrets too.
    roots = [Node(False, 1, {0: Node(value=-1.), 1: Node(value=1.)}),
             Node(False, 1, {0: Node(value=1.), 1: Node(value=-1.)})]
    new, ids, infos = instantiate(roots, seed + 101)
    old, oldids, _ = instantiate(roots, seed + 101)
    new.equilibrium_pass_continual(ids, True, [.2, .8], [.3, .3])
    old.equilibrium_pass_reach_weighted(oldids, True, [.06, .24])
    close(new.last_regret_get(1, 0), -.6)
    close(new.last_regret_get(1, 1), .6)
    close(old.last_regret_get(1, 0), 0.)
    return dict(passed=True, cases=rows, passes=sum(r['passes'] for r in rows),
                transactionalRejections=rejected, oldApiFailsUnequalChanceFixture=True,
                historicalPlayingLossesNotAttributed=True)


def blueprint_oracle(forest, roots, histories, side, chance):
    # Enumerate paths afresh from each source root. Compute conditional leaf
    # payoffs by multiplying terminal-path strategy probabilities directly.
    targets = set(roots); records = {}; branches = {}
    def walk(nid, source, path, boundary_root):
        n = forest.nodes[nid]
        if nid in targets:
            assert boundary_root is None
            boundary_root = nid
            own = math.prod(p for _, who, _, p in path if who == side)
            records[nid] = (chance[source] * own, path)
            branches[nid] = []
        if not n.children:
            if boundary_root is not None:
                prior = records[boundary_root][1]
                continuation = path[len(prior):]
                branches[boundary_root].append(math.prod(p for _, _, _, p in continuation) * n.white_value)
        else:
            for a, child, p in zip(n.actions, n.children, n.probabilities):
                walk(child, source, path + [(n.information, n.owner, a, p)], boundary_root)
    for source in forest.roots:
        walk(source, source, [], None)
    groups = {}
    for root in roots:
        key = str(histories[root][1 if side else 0])
        groups.setdefault(key, []).append(root)
    result = {}
    for key, members in groups.items():
        mass = math.fsum(records[r][0] for r in members)
        q = [records[r][0] / mass for r in members] if mass > 0 else None
        val = math.fsum(w * math.fsum(branches[r]) * (-1 if side else 1) for r, w in zip(members, q)) if q is not None else None
        result[key] = dict(mass=mass, chance=q, value=val)
    return result


def compare_boundary(forest, roots, histories, side, chance):
    actual = boundary(forest, histories, roots, side, chance)
    expected = blueprint_oracle(forest, roots, histories, side, chance)
    for row in actual['groups']:
        e = expected[row['information']]
        close(row['counterfactualMass'], e['mass'])
        if row['supported']:
            close(row['opponentExitValue'], e['value'])
            for a, b in zip(row['conditionalChance'], e['chance']):
                close(a, b)
        else:
            assert row['opponentExitValue'] is None and row['conditionalChance'] is None
    return actual


def blueprint_contracts():
    # Two root histories, different own action probabilities, shared opponent
    # action. Opponent reach .2/.8 must not enter its conditional chance.
    nodes = {}; histories = {}; boundary_roots = []
    for world, p in enumerate((.25, .8)):
        root = world * 10
        nodes[root] = dict(info=world, owner=True, keys=[10,11], children=[root+1,root+2], probabilities=[p,1-p], whiteValue=None)
        nodes[root+1] = dict(info=2, owner=False, keys=[20,21], children=[root+3,root+4], probabilities=[.2,.8], whiteValue=None)
        for offset, val in ((2,0.), (3,1. if world == 0 else -.5), (4,-.3 if world == 0 else .7)):
            nodes[root+offset] = dict(info=3+world, owner=True, keys=[], children=[], probabilities=[], whiteValue=val)
        histories[root+3] = (100+world,200); histories[root+4] = (100+world,201)
        boundary_roots += [root+3,root+4]
    tree = dict(roots=[0,10], nodes=nodes); f = Forest(tree,'analytic')
    b = compare_boundary(f,boundary_roots,histories,True,{0:.3,10:.7})
    expected_mass = .3*.25+.7*.8
    for row in b['groups']:
        close(row['counterfactualMass'],expected_mass)
        close(row['conditionalChance'][0],.075/.635)
        close(row['groupChance'],.5)
    nodes[0]['probabilities']=[0.,1.];nodes[10]['probabilities']=[0.,1.]
    zero = compare_boundary(Forest(tree,'zero'),boundary_roots,histories,True,{0:.3,10:.7})
    assert zero['supportedRoots']==0 and zero['unsupportedRoots']==4
    try:
        Resolve(zero,{r:r for r in boundary_roots})
    except ValueError:
        pass
    else:
        raise AssertionError('Unsupported blueprint silently repaired')
    # The same opponent history cannot forget its distinct previous action.
    bad=dict(histories);bad[4]=(100,200)
    try:
        boundary(f,bad,boundary_roots,True,{0:.3,10:.7})
    except ValueError:
        pass
    else:
        raise AssertionError('Imperfect recall silently accepted')
    return dict(passed=True,analyticMass=expected_mass,unsupportedRefused=True,
                forgottenOwnActionRefused=True,chanceWeightedForBothPlayers=True)


def recorded(plan, index, out):
    case=plan['cases'][index]
    tree=json.loads(Path(case['tree']).read_text())
    graph=json.loads(Path(case['knowledge']).read_text())
    forest=Forest(tree,f'v8-case-{index}')
    histories={int(k):v for k,v in graph['histories'].items()}
    # Explicit model assumption for this diagnostic, NOT the old gadget weights.
    chance={r:1/len(forest.roots) for r in forest.roots}
    result=compare_boundary(forest,graph['retained'],histories,tree['perspective'],chance)
    out.mkdir(parents=True,exist_ok=True)
    with (out/'boundary.json').open('x') as f:json.dump(result,f,indent=2)
    supported={r for row in result['groups'] if row['supported'] for r in row['roots']}
    return dict(passed=True,index=index,groups=len(result['groups']),
                supportedGroups=sum(row['supported'] for row in result['groups']),
                sharedGroups=sum(len(row['roots'])>1 for row in result['groups']),
                supportedRoots=result['supportedRoots'],unsupportedRoots=result['unsupportedRoots'],
                currentRoots=len(graph['current']),supportedCurrentRoots=len(set(graph['current'])&supported),
                totalCounterfactualMass=result['totalCounterfactualMass'],
                diagnosticUniformSourceChance=True,oldGadgetWeightsNotReconstructed=True,
                strengthEvidence=False)
