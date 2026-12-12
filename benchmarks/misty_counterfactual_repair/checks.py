"""Independent terminal-history oracle and exact best responses for Kuhn poker."""
from dataclasses import dataclass, field
import itertools
import math
import random
import time


@dataclass
class Node:
    owner: bool = True
    info: int = 0
    children: dict = field(default_factory=dict)
    value: float | None = None  # White payoff, only at terminal nodes.


def instantiate(roots, seed):
    import fow_rust
    state = random.Random(seed).getstate()[1]
    eng = fow_rust.EqEngine(list(state[:624]), state[624])
    infos = {}
    def add(node):
        nid = eng.add_node(node.owner, node.value is not None, 0., node.value or 0., node.info)
        if node.value is None:
            keys = list(node.children)
            if node.info in infos:
                assert infos[node.info][0] == node.owner and set(infos[node.info][1]) == set(keys)
            infos[node.info] = (node.owner, keys)
            eng.link_children(nid, keys, [add(c) for c in node.children.values()])
        return nid
    return eng, [add(r) for r in roots], infos


def policy(eng, infos):
    return {i: dict(zip(keys, eng.current_strategy(i, keys))) for i, (_, keys) in infos.items()}


def snapshot(eng, infos):
    return {str(i): {str(a): [eng.regret_get(i,a), eng.last_regret_get(i,a),
        eng.last_strategy_get(i,a), eng.visit_count_get(i,a), eng.value_sum_get(i,a),
        eng.value_sq_sum_get(i,a)] for a in keys} for i,(_,keys) in infos.items()}


def exact_regrets(roots, weights, perspective, pi, infos):
    # Enumerate terminal histories. For each ancestor action, multiply every
    # later action and only OTHER-player actions before the ancestor. This
    # oracle does not use the candidate's recursive reach/delta implementation.
    contributions = {(i,a): [] for i,(_,keys) in infos.items() for a in keys}
    def leaves(node, path):
        if node.value is not None:
            yield path, node.value
        else:
            for a, child in node.children.items():
                yield from leaves(child, path+[(node.info,node.owner,a,pi[node.info][a])])
    for root,w in zip(roots,weights):
        for path,payoff in leaves(root,[]):
            for j,(info,owner,action,_) in enumerate(path):
                terms = [p for _,who,_,p in path[:j] if who != owner]
                terms += [p for _,_,_,p in path[j+1:]]
                factor = (w if owner == perspective else 1.) * math.prod(terms)
                contributions[info,action].append(factor * (payoff if owner else -payoff))
    result = {}
    for info,(_,keys) in infos.items():
        cf = {a: math.fsum(contributions[info,a]) for a in keys}
        baseline = math.fsum(pi[info][a]*cf[a] for a in keys)
        result[info] = {a: cf[a]-baseline for a in keys}
    return result


def close(a,b):
    assert math.isclose(a,b,rel_tol=2e-10,abs_tol=2e-10), (a,b)


def toy(side, continuation, own_probability, values, opponent_info, reverse=False):
    target = Node(side,1, {10:Node(value=values[0] if side else -values[0]),
                           11:Node(value=values[1] if side else -values[1])})
    if reverse: target.children = dict(reversed(list(target.children.items())))
    opponent = Node(not side,opponent_info,{20:target,21:Node(value=0.)})
    return Node(side,opponent_info+20,{30:opponent,31:Node(value=.3 if side else -.3)})


def native_oracle_checks(seed_start):
    results = []
    # 36 fixed-profile scenarios. Include own unreachable branches, mixed
    # opponent reach, reordered action lists, asymmetric weights and shared
    # infosets. Six iterative passes test aggregation and predictive regrets.
    for side in (True,False):
        for cont in (0.,.25,1.):
            for own in (0.,.4,1.):
                for reverse in (False,True):
                    seed = seed_start+len(results)
                    roots = [toy(side,cont,own,(1.,-1.),10),
                             toy(side,1.-cont,own,(-.5,.75),11,reverse)]
                    weights = [.2,.8]
                    if reverse: roots.reverse(); weights.reverse()
                    eng, ids, infos = instantiate(roots,seed)
                    for info,p in ((10,cont),(11,1.-cont)):
                        for a,v in ((20,p),(21,1.-p)): eng.seed_regret(info,a,v)
                    for info in (30,31):
                        for a,v in ((30,own),(31,1.-own)): eng.seed_regret(info,a,v)
                    errors = []
                    for iteration in range(6):
                        pi = policy(eng,infos)
                        expected = exact_regrets(roots,weights,side,pi,infos)
                        before = snapshot(eng,infos)
                        eng.equilibrium_pass_reach_weighted(ids,side,weights)
                        for i,(_,keys) in infos.items():
                            for a in keys:
                                delta=expected[i][a];actual=eng.last_regret_get(i,a)
                                close(actual,delta)
                                close(eng.regret_get(i,a),max(0.,before[str(i)][str(a)][0]+delta))
                                errors.append(abs(delta-actual))
                    results.append(dict(seed=seed,side=side,opponentReach=cont,ownReach=own,
                        reversed=reverse,passes=6,maxError=max(errors)))
    assert len(results)==36
    # Transactionality: inconsistent action sets must not partially update.
    eng, ids, infos = instantiate([toy(True,0.,1.,(1.,-1.),10)],seed_start+36)
    extra=eng.add_node(True,False,0.,0.,1)
    leaf=eng.add_node(False,True,0.,1.,100)
    eng.link_children(extra,[99],[leaf])
    before=snapshot(eng,infos)
    rejected=[]
    for roots,weights in ((ids,[]),(ids,[-1.]),(ids,[float('nan')]),(ids,[float('inf')]),
                          ([999999],[1.]),(ids+[extra],[1.,1.])):
        try: eng.equilibrium_pass_reach_weighted(roots,True,weights)
        except ValueError: rejected.append(True)
        else: raise AssertionError('Invalid pass accepted')
        assert snapshot(eng,infos)==before
    return dict(passed=True,cases=results,passes=216,transactionalRejections=len(rejected))


def parity(seed_start):
    rows=[]
    for side in (True,False):
        for method in ('equilibrium_pass_merged_weighted','equilibrium_pass_weighted','equilibrium_pass'):
            seed=seed_start+len(rows)
            roots=[toy(side,.3,.4,(1.,-1.),10),toy(side,.7,.4,(-.5,.75),11)]
            eng,ids,infos=instantiate(roots,seed)
            randomizer=random.Random(seed)
            for i,(_,keys) in sorted(infos.items()):
                for a in keys: eng.seed_regret(i,a,randomizer.random())
            for _ in range(30):
                if method=='equilibrium_pass':getattr(eng,method)(ids,side)
                else:getattr(eng,method)(ids,side,[.2,.8])
            rows.append(dict(seed=seed,side=side,method=method,stats=snapshot(eng,infos),policy=policy(eng,infos)))
    return dict(passed=True,cases=rows)


def kuhn_game(swap=False, reverse=False):
    labels=[(p,card,h) for p,hs in ((0,('','pb')),(1,('p','b'))) for card in range(3) for h in hs]
    index={label:i for i,label in enumerate(labels)}
    deals=list(itertools.permutations(range(3),2))
    if reverse:deals.reverse()
    def build(cards,h):
        if h in ('pp','bp','bb','pbp','pbb'):
            payoff=1. if h=='bp' else -1. if h=='pbp' else (1. if cards[0]>cards[1] else -1.)*(1. if h=='pp' else 2.)
            return Node(value=-payoff if swap else payoff)
        p=len(h)%2
        return Node((p==0)!=swap,index[p,cards[p],h],{a:build(cards,h+s) for a,s in enumerate('pb')})
    return [build(c,'') for c in deals],labels,index,deals


def value(roots,pi):
    def walk(n):
        return n.value if n.value is not None else sum(pi[n.info][a]*walk(c) for a,c in n.children.items())
    return sum(walk(r) for r in roots)/len(roots)


def exploitability(roots,pi,infos):
    responses=[]
    for side in (True,False):
        ids=sorted(i for i,(owner,_) in infos.items() if owner==side)
        vals=[]
        for actions in itertools.product((0,1),repeat=len(ids)):
            alt=dict(pi)
            alt.update({i:{0:float(a==0),1:float(a==1)} for i,a in zip(ids,actions)})
            vals.append(value(roots,alt))
        responses.append(max(vals) if side else min(vals))
    return dict(nashConv=responses[0]-responses[1],whiteBest=responses[0],blackBest=responses[1],value=value(roots,pi))


def kuhn(seed, iterations, swap, reverse):
    start=time.monotonic()
    roots,labels,index,deals=kuhn_game(swap,reverse)
    eng,ids,infos=instantiate(roots,seed)
    assert len(infos)==12 and len(ids)==6
    totals={i:{0:0.,1:0.} for i in infos}
    measures=[]
    for t in range(iterations):
        pi=policy(eng,infos)
        for i,(player,card,h) in enumerate(labels):
            own_reach=pi[index[0,card,'']][0] if h=='pb' else 1.
            for a in (0,1):totals[i][a]+=own_reach*pi[i][a]
        # Equal root weights: common chance factor 1/6 cancels in regret matching.
        eng.equilibrium_pass_reach_weighted(ids,not swap,[1.]*6)
        if t+1 in (100,1000,iterations):
            last=policy(eng,infos)
            avg={i:{a:v/max(1e-300,sum(row.values())) for a,v in row.items()} for i,row in totals.items()}
            measures.append(dict(iterations=t+1,last=exploitability(roots,last,infos),average=exploitability(roots,avg,infos)))
    final=measures[-1]
    expected=1./18 if swap else -1./18
    checks=dict(lastGap=final['last']['nashConv']<=.02,averageGap=final['average']['nashConv']<=.01,
                lastValue=abs(final['last']['value']-expected)<=.02,
                averageValue=abs(final['average']['value']-expected)<=.01)
    return dict(passed=all(checks.values()),checks=checks,seed=seed,swap=swap,reverse=reverse,
                measures=measures,seconds=time.monotonic()-start,lastPolicy=policy(eng,infos),
                note='Average policy is diagnostic only; candidate still returns its last policy.')


def analytic_contracts():
    # An analytic Kuhn Nash equilibrium (alpha=1/3).
    roots,labels,index,_=kuhn_game()
    pi={}
    for i,(p,c,h) in enumerate(labels):
        bet = ((1/3,0.,1.)[c] if h=='' else (0.,2/3,1.)[c]) if p==0 else ((1/3,0.,1.)[c] if h=='p' else (0.,1/3,1.)[c])
        pi[i]={0:1.-bet,1:bet}
    infos={i:(p==0,[0,1]) for i,(p,_,_) in enumerate(labels)}
    result=exploitability(roots,pi,infos)
    close(result['value'],-1/18);close(result['nashConv'],0.)
    uniform={i:{0:.5,1:.5} for i in infos}
    close(value(roots,uniform),.125)
    assert exploitability(roots,uniform,infos)['nashConv']>.5
    # Each owner's reach must cancel out of its own CF regret.
    for side in (True,False):
        roots=[toy(side,0.,0.,(1.,-1.),10)]
        infos={30:(side,[30,31]),10:(not side,[20,21]),1:(side,[10,11])}
        pi={30:{30:0.,31:1.},10:{20:0.,21:1.},1:{10:.5,11:.5}}
        r=exact_regrets(roots,[.5],side,pi,infos);close(r[1][10],0.)
        pi[10]={20:.25,21:.75};r=exact_regrets(roots,[.5],side,pi,infos)
        close(r[1][10],.125);close(r[1][11],-.125)
    return dict(passed=True,knownKuhnEquilibrium=result,uniformValue=.125,analyticCases=8)
