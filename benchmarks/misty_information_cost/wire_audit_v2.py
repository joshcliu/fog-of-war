"""Postgame private-root and payoff audit, independent of native pricing code."""
from collections import Counter
import math


def close(a, b):
    assert math.isfinite(a) and math.isfinite(b)
    assert abs(a-b) <= 1e-11 * max(1., abs(a), abs(b)), (a, b)


def canonical(text, king):
    import chess
    move = chess.Move.from_uci(text)
    if move.from_square == king and king in (4, 60) and move.to_square in (king-4, king+3):
        move = chess.Move(king, king-2 if move.to_square < king else king+2)
    return move.uci()


def cost_row(row, view, side, enabled):
    from referee import FowBoard, fow_moves, observation
    report = row['informationCost']
    assert report['enabled'] is enabled
    from benchmarks.misty_information_cost.local_wire_v2 import expected_flags
    assert report['runtimeFlags'] == expected_flags(enabled)
    state = report['state']
    if state is None:
        assert 'pricedRoots' not in report
        return dict(applied=0, varied=0, transitions=0, exported=0, pricingSeconds=0.)
    assert enabled
    assert state['endpoint'] == row['endpoint'] and state['digest'] == row['digest']
    assert state['coefficient'] == 10_000_000
    eligible = bool(row['enumerationComplete'] and not row['truncated']
                    and row['snapshot']['coverage'] == 'exact' and row['currentWorlds'] > 0)
    assert state['eligible'] == eligible
    assert state['fullSize'] == (row['currentWorlds'] if eligible else None)
    if not state['applied']:
        assert not state['completeRootPricing'] and not state['actionCosts']
        assert 'pricedRoots' not in report and 'physicalRootValue' not in state
        return dict(applied=0, varied=0, transitions=0, exported=0, pricingSeconds=0.)
    assert eligible and state['completeRootPricing']
    assert 0 <= state['pricingSeconds'] <= .020
    roots = report['pricedRoots']
    assert len(roots) == len(set(roots)) == state['roots'] and 0 < len(roots) <= 32
    color = side == 'white'
    boards = [FowBoard(fen) for fen in roots]
    assert all(board.turn == color and observation(board, color) == view for board in boards)
    legal = {m.uci() for m in fow_moves(boards[0])}
    king = boards[0].king(color)
    assert all(b.king(color) == king and {m.uci() for m in fow_moves(b)} == legal for b in boards)
    expected = {}
    for action in sorted(legal):
        views = []
        for board in boards:
            child = board.copy()
            child.push_uci(action)
            views.append(observation(child, color))
        counts = sorted(Counter(views).values())
        entropy = -math.fsum((n/len(roots))*math.log2(n/len(roots)) for n in counts)
        expected[action] = dict(cost=state['fullSize'] * 2**(-entropy)/10_000_000,
                                entropy=entropy, counts=counts)
    assert len(state['partitions']) == len(legal)
    import chess
    for part in state['partitions']:
        frm, to, promotion = part['action']
        key = chess.Move(frm, to, promotion or None).uci()
        check = expected[key]
        assert part['groupSizes'] == check['counts'] and part['groups'] == len(check['counts'])
        close(part['entropy'], check['entropy'])
        close(part['thesisCost'], check['cost'])
    costs = {canonical(k, king): v for k, v in state['actionCosts'].items()}
    assert set(costs) == legal and len(costs) == len(state['actionCosts'])
    for action, value in costs.items():
        close(value, expected[action]['cost'])
    exported = int('physicalRootValue' in state)
    if exported:
        policy = report['policy']; values = report['actionValues']
        assert policy and all(math.isfinite(p) and p >= 0 for p in policy.values())
        close(math.fsum(policy.values()), 1.)
        assert set(policy) <= set(state['actionCosts'])
        net = math.fsum(p * values[m] for m, p in policy.items() if m in values)
        cost = math.fsum(p * state['actionCosts'][m] for m, p in policy.items() if m in values)
        close(state['netRootValue'], net)
        close(state['expectedInformationCost'], cost)
        close(state['physicalRootValue'], net+cost)
        close(report['previousValueAfter'], net+cost)
    if row['source'] in ('search', 'search_checkpoint'):
        assert exported and roots == row['roots']
    spread = max(costs.values())-min(costs.values())
    return dict(applied=1, varied=int(spread >= 1e-6), exported=exported,
                transitions=len(roots)*len(legal), pricingSeconds=state['pricingSeconds'])


def audit_game(plan, spec, replay, groups):
    from benchmarks.misty_tree_capacity.safety import audit
    from benchmarks.misty_capacity_early.terminal_review import replay_truth
    replay_truth(replay, spec)
    sides = [spec['color'], 'black' if spec['color'] == 'white' else 'white']
    startup = audit(replay, dict(zip(sides, groups)), dict.fromkeys(sides, 8192), spec)
    checks = []
    for index, rows in enumerate(groups):
        assert rows
        previous = None
        for row in rows:
            assert row['error'] is None and row['virtualBytes'] == 0
            assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
            assert len(row['roots']) <= 32 and row['currentWorlds'] <= 262144
            assert 'rootReuse' not in row and 'timingProfile' not in row and 'lazyMaterial' not in row
            report = row['informationCost']
            if previous is not None:
                close(report['previousValueBefore'], previous)
            previous = report['previousValueAfter']
            value = cost_row(row, replay['frames'][row['ply']][sides[index]], sides[index], index == 0)
            if index == 0:
                checks.append(value)
    return dict(passed=True, startup=startup, decisions=[len(g) for g in groups],
        emergencies=[sum(r['source'] == 'emergency' for r in g) for g in groups],
        appliedDecisions=sum(x['applied'] for x in checks),
        variedDecisions=sum(x['varied'] for x in checks),
        physicalExports=sum(x['exported'] for x in checks),
        auditedTransitions=sum(x['transitions'] for x in checks),
        maxPricingSeconds=max(x['pricingSeconds'] for x in checks),
        ordinaryPrivateHistory=True, preparationOutsideClock=False,
        newSampling=False, strengthEvidence=False, linuxValidated=False)
