"""Exact terminal-history checks for mixed root entries and gadget utilities."""
import copy
import math
import random

from benchmarks.misty_counterfactual_repair.checks import Node, instantiate, policy, snapshot, close
from benchmarks.continual_search.resolve_checks import core, terminal_regrets, value
from research.continual_search.mixed_resolve import MixedResolve


def shifted(node, offset):
    if node.value is not None:
        return Node(value=node.value + offset)
    return Node(node.owner, node.info, {a: shifted(c, offset) for a, c in node.children.items()})


def checks(seed):
    cases = []; errors = []
    for side in (True, False):
        for within in ((.2, .8), (.8, .2), (0., 1.)):
            for prior in ((.7, .3), (.1, .9)):
                for initial in ((0., 0.), (1., 1.), (.35, .65), (1., 0.)):
                    roots = [core(side, j) for j in range(3)]
                    eng, ids, infos = instantiate(roots, seed + len(cases))
                    groups = [dict(information='shared', roots=[0, 1], conditionalChance=list(within),
                                   groupChance=prior[0], opponentExitValue=.15, supported=True),
                              dict(information='other', roots=[2], conditionalChance=[1.],
                                   groupChance=prior[1], opponentExitValue=-.25, supported=True)]
                    record = dict(side=side, groups=groups)
                    resolver = MixedResolve(record, dict(enumerate(ids)))
                    for r, p in zip(resolver.resolve, initial):
                        r.regret = [p, 1-p]
                    resolver.maxmargin.regret = [.8, .2]
                    rng = random.Random(seed + len(cases))
                    for i, (_, keys) in infos.items():
                        for a in keys:
                            eng.seed_regret(i, a, rng.random())
                    for iteration in range(12):
                        pi = policy(eng, infos)
                        state = resolver.profile()
                        rf = state['resolve']; mm = state['maxmargin']
                        pm = max(p[0] for p in rf)
                        w = [pm * prior[g] * rf[g][0] + (1-pm) * mm[g] for g in range(2)]
                        if iteration == 0 and initial == (0., 0.):
                            assert pm == 0 and w == mm and math.isclose(sum(w), 1.)
                        if iteration == 0 and initial == (1., 1.):
                            assert pm == 1 and w == list(prior)
                        # Independent complete terminal histories: a synthetic
                        # opponent entrance followed by group-specific chance.
                        # The synthetic entrance itself is NOT being optimized.
                        full = []; chance = []; full_infos = dict(infos); full_pi = dict(pi)
                        follow = []; resolve_expected = []
                        sign = -1 if side else 1
                        for g, row in enumerate(groups):
                            gid = 100 + g
                            full_infos[gid] = (not side, [0, 1])
                            full_pi[gid] = {0: w[g], 1: 1-w[g]}
                            rfull = []
                            for root, q in zip(row['roots'], row['conditionalChance']):
                                full.append(Node(not side, gid, {0: roots[root], 1: Node(value=0.)}))
                                chance.append(q)
                                rfull.append(Node(not side, gid, {0: shifted(roots[root], -sign*row['opponentExitValue']), 1: Node(value=0.)}))
                            rp = dict(pi); rp[gid] = dict(enumerate(rf[g]))
                            ri = dict(infos); ri[gid] = (not side, [0, 1])
                            resolve_expected.append(terminal_regrets(rfull, row['conditionalChance'], rp, ri)[gid])
                            follow.append(math.fsum(q * value(roots[r], pi) for r, q in zip(row['roots'], row['conditionalChance'])) * sign - row['opponentExitValue'])
                        expected = terminal_regrets(full, chance, full_pi, full_infos)
                        # A standalone root where the opponent chooses a margin
                        # provides an independent terminal-game oracle for MM.
                        mmroot = Node(not side, 900, {g: Node(value=sign*v) for g, v in enumerate(follow)})
                        mme = terminal_regrets([mmroot], [1.], {900:dict(enumerate(mm))}, {900:(not side,[0,1])})[900]
                        before = snapshot(eng, infos)
                        rbefore = [r.regret[:] for r in resolver.resolve]; mbefore = resolver.maxmargin.regret[:]
                        entries = resolver.entries('fixed-profile')
                        offset = 0
                        for g, row in enumerate(groups):
                            for q in row['conditionalChance']:
                                e = entries[ids[offset]]; offset += 1
                                close(e.chance, q); close(e.black if side else e.white, w[g])
                                close(e.white if side else e.black, 1.)
                        update = resolver.step(eng)
                        for info, (_, keys) in infos.items():
                            for a in keys:
                                actual = eng.last_regret_get(info, a); delta = expected[info][a]
                                close(actual, delta)
                                close(eng.regret_get(info,a), max(0., before[str(info)][str(a)][0]+delta))
                                errors.append(abs(actual-delta))
                        for g in range(2):
                            close(update['opponentMargins'][g], follow[g])
                            for a in (0,1):
                                d = resolve_expected[g][a]
                                close(resolver.resolve[g].last[a], d)
                                close(resolver.resolve[g].regret[a], max(0.,rbefore[g][a]+d))
                            close(resolver.maxmargin.last[g], mme[g])
                            close(resolver.maxmargin.regret[g], max(0., mbefore[g]+mme[g]))
                    cases.append(dict(side=side,within=within,prior=prior,initial=initial,passes=12))
    # Non-game contract: invalid priors/partitions must fail before a native call.
    rejected = 0
    for mutation in ('zero-prior','bad-q','duplicate-root','duplicate-group','unsupported','nan-exit'):
        bad = copy.deepcopy(record); rows = bad['groups']
        if mutation == 'zero-prior': rows[0]['groupChance'] = 0.; rows[1]['groupChance'] = 1.
        elif mutation == 'bad-q': rows[0]['conditionalChance'] = [.2,.2]
        elif mutation == 'duplicate-root': rows[1]['roots'] = [rows[0]['roots'][0]]
        elif mutation == 'duplicate-group': rows[1]['information'] = rows[0]['information']
        elif mutation == 'unsupported': rows[0]['supported'] = False
        else: rows[0]['opponentExitValue'] = float('nan')
        try: MixedResolve(bad, dict(enumerate(ids)))
        except ValueError: rejected += 1
        else: raise AssertionError('Invalid mixed boundary accepted: '+mutation)
    return dict(passed=True,cases=cases,passes=sum(c['passes'] for c in cases),
                maxError=max(errors),rejectedInputs=rejected,allExitUsesMaxmargin=True,
                chanceAndOpponentReachSeparated=True,bothColors=True,strengthEvidence=False)
