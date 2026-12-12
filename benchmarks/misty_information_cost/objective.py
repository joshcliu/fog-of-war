"""Root-only information cost; physical values cross the turn boundary."""
import math
import os
import time

from benchmarks.misty_information_cost.diagnostic import collect

COEFFICIENT = 10_000_000


def context(engine):
    if os.environ.get('FOW_INFORMATION_COST') != '1':
        return None
    if os.environ.get('FOW_EQ_SEED_ONCE') != '1' or os.environ.get('FOW_EQ_CF_REACH') != '1':
        raise ValueError('Information cost requires the corrected fresh-tree solver')
    if engine.carryover_subtree or engine.carryover_infosets:
        raise ValueError('Information cost does not support tree/infoset carryover')
    if not engine.gadget_iterative:
        raise ValueError('Information cost study uses iterative resolving')
    enum = engine.enumerator
    snapshot = enum.snapshot
    enum.validate(snapshot)
    stats = enum.native.stats()
    exact = snapshot.coverage == 'exact' and stats[3] and not stats[4]
    count = enum.size
    eligible = bool(exact and 0 < count <= 262144)
    return dict(eligible=eligible, applied=False, completeRootPricing=False,
                reason='exact current support' if eligible else 'unknown or empty full support',
                fullSize=count if eligible else None, coefficient=COEFFICIENT,
                endpoint=snapshot.endpoint, digest=snapshot.digest, actionCosts={})


def price_roots(eng, root_ids, boards, perspective, state):
    """Expand each root once, then publish prices only for a complete partition.

    Engine wrappers own deadline checks. No leaf evaluator, RNG or new belief
    generation occurs here. The caller seeds these cached child tuples once.
    """
    if state is None or not state['eligible']:
        return None
    import chess
    import fow_bounded
    assert root_ids and len(root_ids) == len(boards) <= 32
    assert len(set(root_ids)) == len(root_ids)
    assert all(b.turn == perspective for b in boards)
    started=time.monotonic()
    expansions=[]
    for rid in root_ids:
        assert eng.node_children(rid) == ([], []), 'Root was expanded twice'
        expansions.append(eng.expand_node(rid,perspective))
    fow_bounded.check()
    king=boards[0].king(perspective)
    assert all(b.king(perspective)==king for b in boards)
    rows=collect(expansions,perspective,king,state['fullSize'])
    lookup={tuple(r['action']):r['thesisCost'] for r in rows}
    costs=[];action_costs={}
    for children in expansions:
        values=[]
        for frm,to,promo,*_ in children:
            canonical_to=to
            if frm==king and frm in (4,60) and to in (frm-4,frm+3):
                canonical_to=frm-2 if to<frm else frm+2
            cost=lookup[frm,canonical_to,promo]
            assert math.isfinite(cost) and 0 <= cost <= state['fullSize']/COEFFICIENT
            key=chess.Move(frm,to,promo or None).uci()
            if key in action_costs:assert action_costs[key]==cost
            action_costs[key]=cost;values.append(cost)
        costs.append(values)
    fow_bounded.check()
    eng.set_root_information_costs(root_ids,costs,perspective)
    # Nothing consumes this state before the whole native assignment succeeds.
    state.update(applied=True,completeRootPricing=True,actionCosts=action_costs,
                 roots=len(root_ids),partitions=rows,pricingSeconds=time.monotonic()-started)
    return dict(zip(root_ids,expansions))


def physical_previous_value(solution,state):
    if state is None or not state['applied']:
        return solution.value_at_root
    # value_at_root is sum p(a)*unweighted visit-mean(a), for visited actions.
    # Every visit mean contains the same c(a), hence add precisely that term.
    correction=math.fsum(p*state['actionCosts'][move.uci()]
        for move,p in solution.strategy_at_root.items() if move in solution.action_values_at_root)
    physical=solution.value_at_root+correction
    state.update(netRootValue=solution.value_at_root,expectedInformationCost=correction,
                 physicalRootValue=physical,blueprintExport='physical continuation utility')
    return physical
