"""Independent payoff oracles for a once-paid, persistent root action cost."""
import math
import random

from benchmarks.misty_counterfactual_repair.checks import (
    Node, close, exact_regrets, policy, snapshot,
)


def engine(seed):
    import fow_rust
    state = random.Random(seed).getstate()[1]
    e = fow_rust.EqEngine(list(state[:624]), state[624])
    e.set_seed_once(True)
    e.set_private_castling(True)
    return e


def terminal_contracts(seed):
    results = []
    # The oracle pays the cost directly in terminal utilities. The candidate
    # receives untouched raw payoffs and a separate action-cost assignment.
    for side in (True, False):
        for zero in (True, False):
            e = engine(seed); ref = engine(seed)
            roots, ref_roots, models, infos = [], [], [], {1: (side, [10, 11])}
            raw = [[1., -.4], [-1., 0.]]
            costs = [0., 0.] if zero else [.023, .001]
            for i, row in enumerate(raw):
                r = e.add_node(side, False, 0., 0., 1)
                rr = ref.add_node(side, False, 0., 0., 1)
                children, other, leaves = [], [], {}
                for j, value in enumerate(row):
                    net = value-costs[j]; white = value if side else -value
                    children.append(e.add_node(not side, True, value, white, 10+i*2+j))
                    other.append(ref.add_node(not side, True, net, net if side else -net, 10+i*2+j))
                    leaves[10+j] = Node(value=net if side else -net)
                e.link_children(r, [10,11], children); ref.link_children(rr,[10,11],other)
                roots.append(r); ref_roots.append(rr); models.append(Node(side,1,leaves))
            e.set_root_information_costs(roots, [costs]*2, side)
            for r, rr, values in zip(roots, ref_roots, raw):
                e.seed_expansion(r, values, side)
                ref.seed_expansion(rr, [v-c for v,c in zip(values,costs)], side)
            for iteration in range(8):
                expected = exact_regrets(models,[.3,.7],side,policy(e,infos),infos)
                e.equilibrium_pass_reach_weighted(roots,side,[.3,.7])
                ref.equilibrium_pass_reach_weighted(ref_roots,side,[.3,.7])
                for a in (10,11): close(e.last_regret_get(1,a),expected[1][a])
                assert snapshot(e,infos)==snapshot(ref,infos)
                assert e.root_node_values(roots,side)==ref.root_node_values(ref_roots,side)
                assert e.root_child_values(roots,side)==ref.root_child_values(ref_roots,side)
                for a in (10,11): close(e.puct_get(1,a,1.4),ref.puct_get(1,a,1.4))
            before = snapshot(e,infos)
            for r, values in zip(roots,raw): e.seed_expansion(r,values,side)
            assert snapshot(e,infos)==before
            assert e.root_child_values(roots,side)==ref.root_child_values(ref_roots,side)
            results.append(dict(side=side,zeroCost=zero,passes=8,terminalAndGadgetValues=True,
                                counterfactualRegrets=True,puct=True,noDoublePayment=True))
    return results


def invalid_contracts(seed):
    checked = []
    def fresh():
        e=engine(seed);r=e.add_node(True,False,0.,0.,1)
        cs=[e.add_node(False,True,v,v,10+i) for i,v in enumerate([1.,-.5])]
        e.link_children(r,[10,11],cs)
        return e,r,cs
    def state(e,r,cs):
        return (e.root_child_values([r],True),[e.node_information_cost(c) for c in cs],
                [e.node_leaf_value(c) for c in cs],snapshot(e,{1:(True,[10,11])}))
    errors = [([],[],True),([0],[],True),([0],[[.1]],True),([999],[[.1,.2]],True),
              ([0,0],[[.1,.2],[.1,.2]],True),([0],[[-.1,.2]],True),
              ([0],[[float('nan'),.2]],True),([0],[[float('inf'),.2]],True),
              ([0],[[1.1,.2]],True),([0],[[.1,.2]],False)]
    for i,args in enumerate(errors):
        e,r,cs=fresh();before=state(e,r,cs)
        try:e.set_root_information_costs(*args)
        except ValueError:pass
        else:raise AssertionError(('accepted invalid assignment',i))
        assert state(e,r,cs)==before;checked.append('invalid-'+str(i))
    for kind in ('repeated','seeded','visited','aliased-child','expanded-child'):
        e,r,cs=fresh()
        if kind=='repeated':e.set_root_information_costs([r],[[.1,.2]],True)
        elif kind=='seeded':e.seed_expansion(r,[1.,-.5],True)
        elif kind=='visited':e.equilibrium_pass_reach_weighted([r],True,[1.])
        elif kind=='aliased-child':e.link_children(r,[10,11],[cs[0],cs[0]])
        else:e.link_children(cs[0],[22],[e.add_node(True,True,0.,0.,20)])
        before=state(e,r,cs)
        try:e.set_root_information_costs([r],[[.1,.2]],True)
        except ValueError:pass
        else:raise AssertionError(('accepted nonfresh assignment',kind))
        assert state(e,r,cs)==before;checked.append(kind)
    e,r,cs=fresh();e.set_root_information_costs([r],[[.1,.2]],True);before=state(e,r,cs)
    try:e.seed_expansion(r,[1.,-.5],False)
    except ValueError:pass
    else:raise AssertionError('changed perspective accepted')
    assert state(e,r,cs)==before;checked.append('seed-perspective')
    return checked


def growth_contracts(seed):
    import chess
    fens=[chess.STARTING_FEN,
        'rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1',
        'r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1',
        'r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1',
        '4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1',
        '4k3/8/8/8/3Pp3/8/8/4K3 b - d3 0 1',
        '4k3/P7/8/8/8/8/8/4K3 w - - 0 1',
        '4k3/8/8/8/8/8/p7/4K3 b - - 0 1',
        '4k3/4R3/8/8/8/8/8/4K3 w - - 0 1',
        '4k3/8/8/8/8/8/4r3/4K3 b - - 0 1']
    results=[]
    for case,fen in enumerate(fens):
        side=chess.Board(fen).turn;e=engine(seed+case);root=e.add_root_from_fen(fen)
        children=e.expand_node(root,side);costs=[.0001*(i+1) for i in range(len(children))]
        e.set_root_information_costs([root],[costs],side)
        raw={root:0.}; expected_cost={root:0.}; seeded=[]; terminal_count=0
        def seed_children(parent,rows,costs):
            nonlocal terminal_count
            values=[]
            for i,row in enumerate(rows):
                cid,terminal,terminal_value=row[3:6]
                # Deterministic bounded test leaf values; no Stockfish or truth.
                value=terminal_value if terminal else ((cid*37)%101-50)/100
                raw[cid]=value;expected_cost[cid]=costs[i];values.append(value)
                terminal_count+=int(terminal)
                close(e.node_information_cost(cid),costs[i])
                if terminal:close(e.root_node_values([cid],side)[0],terminal_value-costs[i])
            e.seed_expansion(parent,values,side);seeded.append(parent)
            for row,value,cost in zip(rows,values,costs):close(e.node_leaf_value(row[3]),value-cost)
        seed_children(root,children,costs)
        frontier=[r[3] for r in children if not r[4]][:2]
        for depth in range(3):
            next_frontier=[]
            for nid in frontier:
                before=e.node_fen(nid)
                try:e.expand_node(nid,not side)
                except ValueError:pass
                else:raise AssertionError('changed expansion perspective accepted')
                assert e.node_children(nid)==([],[]) and e.node_fen(nid)==before
                rows=e.expand_node(nid,side)
                if rows:
                    seed_children(nid,rows,[expected_cost[nid]]*len(rows))
                    next_frontier.extend(r[3] for r in rows if not r[4])
            frontier=next_frontier[:2]
        infos={}
        def model(nid):
            keys,cs=e.node_children(nid)
            if not cs or e.node_is_terminal(nid):
                net=raw[nid]-expected_cost[nid]
                return Node(value=net if side else -net)
            info=e.node_infoset(nid);owner=e.node_to_move_white(nid)
            if info in infos:assert infos[info]==(owner,keys)
            infos[info]=(owner,keys)
            return Node(owner,info,{k:model(c) for k,c in zip(keys,cs)})
        tree=model(root)
        def value(node,pi):
            if node.value is not None:return node.value if side else -node.value
            return math.fsum(pi[node.info][k]*value(c,pi) for k,c in node.children.items())
        max_error=0.
        for _ in range(8):
            pi=policy(e,infos);expected=exact_regrets([tree],[1.],side,pi,infos)
            e.equilibrium_pass_reach_weighted([root],side,[1.])
            for info,(_,keys) in infos.items():
                for k in keys:
                    actual=e.last_regret_get(info,k);close(actual,expected[info][k])
                    max_error=max(max_error,abs(actual-expected[info][k]))
            close(e.root_node_values([root],side)[0],value(tree,policy(e,infos)))
        # New frontier evaluations replace raw estimates, never the paid cost.
        for parent in seeded:
            _,cs=e.node_children(parent)
            e.seed_expansion(parent,[raw[c] for c in cs],side)
            for cid in cs:close(e.node_leaf_value(cid),raw[cid]-expected_cost[cid])
        close(e.root_node_values([root],side)[0],value(tree,policy(e,infos)))
        results.append(dict(fen=fen,side=side,nodes=len(raw),expansions=len(seeded),
                            terminalNodes=terminal_count,passes=8,maxRegretError=max_error))
    assert sum(r['terminalNodes'] for r in results)>0
    return results


def run(seed):
    # A cost can change first-infoset initialization; later raw reseeding must
    # not undo either that cost or the already learned strategy.
    for side in (True,False):
        e=engine(seed);r=e.add_node(side,False,0.,0.,1)
        cs=[e.add_node(not side,False,v,0.,10+i) for i,v in enumerate([.01,.009])]
        e.link_children(r,[10,11],cs)
        e.set_root_information_costs([r],[[.02,0.]],side)
        e.seed_expansion(r,[.01,.009],side)
        assert e.current_strategy(1,[10,11])==[0.,1.]
        e.seed_expansion(r,[.03,.009],side)
        assert e.current_strategy(1,[10,11])==[0.,1.]
        close(e.node_leaf_value(cs[0]),.01)
    return dict(passed=True,initializationUsesNetPayoff=True,terminalCases=terminal_contracts(seed),
                rejected=invalid_contracts(seed+100),growthCases=growth_contracts(seed+200),
                controllerIntegrated=False,strengthEvidence=False,newGames=0)
