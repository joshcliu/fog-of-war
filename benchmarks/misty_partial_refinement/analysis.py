"""Fixed-profile partial-pruning feasibility; never a playing solver.

Both players use the same frozen strategy. Only opponent-zero paths may be
skipped for a player's counterfactual regrets. Root information-set value
moments are separately reconstructed, including zero-weight roots. Non-root
expansion statistics are deliberately NOT claimed equivalent.
"""
import math


def analyse(tree):
    nodes = {int(k): v for k, v in tree['nodes'].items()}
    roots, weights, perspective = tree['roots'], tree['weights'], tree['perspective']
    assert len(roots) == len(weights) and roots
    assert all(math.isfinite(w) and w >= 0 for w in weights)
    infos = {}
    for n in nodes.values():
        if n['children']:
            key = n['info']
            item = (n['owner'], tuple(n['keys']))
            if key in infos:
                assert infos[key][0] == item[0] and set(infos[key][1]) == set(item[1])
            infos[key] = item
            assert len(n['keys']) == len(n['children']) == len(n['probabilities'])
            assert all(math.isfinite(p) and p >= 0 for p in n['probabilities'])
            assert math.isclose(sum(n['probabilities']), 1., abs_tol=1e-12)
    full = {i: {k: 0. for k in keys} for i, (_, keys) in infos.items()}
    pruned = {i: {k: 0. for k in keys} for i, (_, keys) in infos.items()}
    root_infos = {nodes[r]['info'] for r in roots if nodes[r]['children']}
    moments = {i: {k: [0, 0., 0.] for k in infos[i][1]} for i in root_infos}
    reconstructed = {i: {k: [0, 0., 0.] for k in infos[i][1]} for i in root_infos}
    counts = dict(full=0, partial=0, zeroReachSkipped=0, rootValueExtra=0,
                  skippedRegretHistories=0, nonRootStatsNotPreserved=0)
    root_occurrences = []
    full_values, cache = {}, {}

    def walk(nid, wr, br):
        counts['full'] += 1
        n = nodes[nid]
        if not n['children']:
            return n['whiteValue']
        cvs = []
        value = 0.
        for p, child in zip(n['probabilities'], n['children'], strict=True):
            cv = walk(child, wr*p if n['owner'] else wr, br if n['owner'] else br*p)
            cvs.append(cv)
            value += p*cv
        sign = 1. if n['owner'] else -1.
        reach = br if n['owner'] else wr
        full_values[nid] = value
        for k, cv in zip(n['keys'], cvs, strict=True):
            full[n['info']][k] += reach*sign*(cv-value)
            if n['info'] in root_infos:
                m = moments[n['info']][k]
                m[0] += 1; m[1] += sign*cv; m[2] += cv*cv
        if n['info'] in root_infos:
            root_occurrences.append(nid)
        else:
            counts['nonRootStatsNotPreserved'] += 1
        if reach == 0.:
            counts['skippedRegretHistories'] += 1
        return value

    for root, weight in zip(roots, weights, strict=True):
        walk(root, 1. if perspective else weight, weight if perspective else 1.)

    def partial(nid, player, opponent_reach):
        if opponent_reach == 0.:
            counts['zeroReachSkipped'] += 1
            return 0.
        counts['partial'] += 1
        n = nodes[nid]
        if not n['children']:
            cache[nid] = n['whiteValue']
            return n['whiteValue']
        cvs = []
        value = 0.
        for p, child in zip(n['probabilities'], n['children'], strict=True):
            reach = opponent_reach if n['owner'] == player else opponent_reach*p
            cv = partial(child, player, reach)
            cvs.append(cv)
            value += p*cv
        if n['owner'] == player:
            sign = 1. if player else -1.
            for k, cv in zip(n['keys'], cvs, strict=True):
                pruned[n['info']][k] += opponent_reach*sign*(cv-value)
        # Reached nodes return the exact fixed-profile value. A zero-reach
        # return above is never cached, since it is only a skipped placeholder.
        cache[nid] = value
        return value

    for player in (True, False):
        for root, weight in zip(roots, weights, strict=True):
            partial(root, player, weight if player == perspective else 1.)

    def value_only(nid):
        if nid in cache:
            return cache[nid]
        counts['rootValueExtra'] += 1
        n = nodes[nid]
        if not n['children']:
            value = n['whiteValue']
        else:
            value = 0.
            for p, child in zip(n['probabilities'], n['children'], strict=True):
                if p:
                    value += p*value_only(child)
        cache[nid] = value
        return value

    # Full-width root action values remain necessary for final commit. Preserve
    # their unweighted moments, even if every gadget weight is zero, and count
    # all extra value work against the proposed saving.
    for nid in root_occurrences:
        n = nodes[nid]; sign = 1. if n['owner'] else -1.
        for k, child in zip(n['keys'], n['children'], strict=True):
            cv = value_only(child); m = reconstructed[n['info']][k]
            m[0] += 1; m[1] += sign*cv; m[2] += cv*cv
    errors = [abs(full[i][k]-pruned[i][k]) for i in infos for k in full[i]]
    errors += [abs(moments[i][k][j]-reconstructed[i][k][j])
               for i in root_infos for k in moments[i] for j in range(3)]
    assert all(math.isfinite(e) and e < 2e-10 for e in errors), max(errors)
    work = counts['partial'] + counts['rootValueExtra']
    return dict(passed=True, counts=counts, fullRegrets=full, partialRegrets=pruned,
                rootMoments=moments, reconstructedRootMoments=reconstructed,
                maxError=max(errors, default=0.), relativeNodeVisits=work/counts['full'],
                visitReduction=1.-work/counts['full'], rootInfos=sorted(root_infos),
                nodeVisitsAreNotTimings=True, nonRootExpansionStatsEquivalent=False)


def snapshot(engine, roots, weights, perspective):
    """Read actual private search trees without adding nodes or RNG draws."""
    nodes = {}
    def visit(nid):
        if nid in nodes:
            return
        children = engine.node_children(nid)
        keys, ids = children if children else ([], [])
        info = engine.node_infoset(nid)
        nodes[nid] = dict(info=info, owner=engine.node_to_move_white(nid),
            keys=list(keys), children=list(ids),
            probabilities=list(engine.current_strategy(info, keys)) if ids else [],
            whiteValue=None)
        if not ids:
            value = engine.root_node_values([nid], perspective)[0]
            nodes[nid]['whiteValue'] = value if perspective else -value
        for child in ids:
            visit(child)
    for root in roots:
        visit(root)
    return dict(nodes=nodes, roots=list(roots), weights=list(weights), perspective=perspective)
