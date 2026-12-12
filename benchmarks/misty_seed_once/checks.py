"""Independent state-preservation contracts for first-infoset seeding."""
import random


def branch(eng, side, info, values):
    parent=eng.add_node(side,False,0.,0.,info)
    children=[eng.add_node(not side,False,v,0.,100+i) for i,v in enumerate(values)]
    eng.link_children(parent,[10,11],children)
    return parent


def snapshot(eng, info):
    return dict(policy=eng.current_strategy(info,[10,11]),stats=[[
        eng.regret_get(info,k),eng.last_regret_get(info,k),eng.last_strategy_get(info,k),
        eng.visit_count_get(info,k),eng.value_sum_get(info,k),eng.value_sq_sum_get(info,k)]
        for k in (10,11)])


def run(seed):
    import fow_rust as native
    words = random.Random(seed).getstate()[1]
    def engine():
        e = native.EqEngine(list(words[:624]), words[624])
        e.set_seed_once(True)
        return e
    cases = []
    for side in (True, False):
        for perspective in (True, False):
            for shared in (True, False):
                e = engine()
                first = branch(e, side, 1, [.8, -.6])
                e.seed_expansion(first, [.8, -.6], perspective)
                expected = [1., 0.] if side == perspective else [0., 1.]
                assert snapshot(e, 1)['policy'] == expected
                for _ in range(8):
                    e.equilibrium_pass_merged_weighted([first], perspective, [1.])
                before = snapshot(e, 1)
                second = branch(e, side, 1 if shared else 2, [0., 0.])
                e.seed_expansion(second, [-.6, .8], perspective)
                assert snapshot(e, 1) == before
                _, children = e.node_children(second)
                assert [e.node_leaf_value(n) for n in children] == [-.6, .8]
                if not shared:
                    assert snapshot(e, 2)['policy'] == expected[::-1]
                cases.append(dict(side=side, perspective=perspective, shared=shared,
                                  allStatsPreserved=True, newLeafValuesUpdated=True))
    # Re-expansion before any CFR visit must preserve first initialization too.
    orders = []
    for reverse in (False, True):
        e = engine()
        nodes = [branch(e, True, 1, [.8,-.6]), branch(e, True, 1, [-.6,.8])]
        for i in ([1,0] if reverse else [0,1]):
            e.seed_expansion(nodes[i], [[.8,-.6],[-.6,.8]][i], True)
        result = snapshot(e, 1)['policy']
        assert result == ([0.,1.] if reverse else [1.,0.])
        orders.append(result)
    # Full reset clears initialization; preserved infosets retain their state.
    for keep in (False, True):
        e = engine(); n = branch(e, True, 1, [.8,-.6]); e.seed_expansion(n,[.8,-.6],True)
        before = snapshot(e, 1)
        getattr(e, 'reset_tree_keep_infosets' if keep else 'reset_tree')(list(words[:624]),words[624])
        n = branch(e, True, 1, [-.6,.8]); e.seed_expansion(n,[-.6,.8],True)
        assert (snapshot(e,1) == before) == keep
        if not keep: assert snapshot(e,1)['policy'] == [0.,1.]
    # Failed and empty expansions cannot consume the first initialization.
    e = engine(); empty = e.add_node(True,False,0.,0.,1); e.seed_expansion(empty,[],True)
    n = branch(e,True,1,[.8,-.6]); before = snapshot(e,1)
    try: e.seed_expansion(n,[.8],True)
    except ValueError: pass
    else: raise AssertionError('Mismatched values accepted')
    assert snapshot(e,1) == before
    e.seed_expansion(n,[.8,-.6],True); assert snapshot(e,1)['policy'] == [1.,0.]
    try: e.set_seed_once(False)
    except ValueError: pass
    else: raise AssertionError('Live-tree policy changed')
    # Imported/explicit regret state also belongs to an initialized minimizer.
    e = engine(); n = branch(e,True,1,[.8,-.6]); e.seed_regret(1,10,.25);e.seed_regret(1,11,.75)
    before = snapshot(e,1); e.seed_expansion(n,[.8,-.6],True); assert snapshot(e,1) == before
    return dict(passed=True,cases=cases,firstHistoryPolicies=orders,
        resetAndCarryover=True,emptyAndInvalid=True,explicitStatePreserved=True)
