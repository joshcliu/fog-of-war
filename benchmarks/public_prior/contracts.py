"""Selection/RNG/restore tests without Stockfish or referee state."""
from collections import Counter
import math
import random


def state(seed):
    st=random.Random(seed).getstate()[1];return list(st[:624]),st[624]


def tree(seed,side=True):
    import fow_rust
    e=fow_rust.EqEngine(*state(seed));e.seed_select_rng(*state(seed+1))
    root=e.add_node(side,False,0.,0.,0)
    leaves=[e.add_node(not side,False,v,0.,i+1) for i,v in enumerate((.2,.4,-.8))]
    e.link_children(root,[10,20,30],leaves)
    for k,v in zip((10,20,30),(.1,.9,0.)):e.seed_regret(0,k,v)
    return e,root,leaves


def run(seed):
    reports=[]
    for side in (False,True):
        a,r,_=tree(seed+int(side),side);b,s,_=tree(seed+int(side),side)
        for _ in range(200):
            assert a.select_leaf(r,side)==b.select_leaf_with_root_prior(s,side,[],[],0.)[0]
            assert a.select_leaf(r,not side)==b.select_leaf_with_root_prior(s,not side,[],[],.25)[0]
        # Invalid inputs fail before consuming RNG or changing the tree.
        rejected=0
        for keys,p,mix in [([10,20,30],[.2,.3,.5],-1.),([10,20,30],[.2,.3,float('nan')],.25),
                           ([10,20,30],[.2,.8,0.],.25),([10,10,30],[.2,.3,.5],.25),
                           ([10,20,40],[.2,.3,.5],.25),([10,20],[.5,.5],.25)]:
            try:b.select_leaf_with_root_prior(s,side,keys,p,mix)
            except ValueError:rejected+=1
            else:raise AssertionError('Malformed exploration accepted')
            assert a.select_leaf(r,side)==b.select_leaf(s,side)
        # Force the proposal branch: zero-regret action still has support.
        e,root,leaves=tree(seed+20,side);e.set_kluss_keep_from([root],0)
        keep=e.kluss_keep_snapshot();counts=Counter()
        for _ in range(20000):
            leaf,used,key=e.select_leaf_with_root_prior(root,side,[30,10,20],[.6,.1,.3],1.)
            assert used and leaf==leaves[[10,20,30].index(key)];counts[key]+=1
        assert e.kluss_keep_snapshot()==keep
        assert all(abs(counts[k]/20000-p)<.015 for k,p in zip((10,20,30),(.1,.3,.6)))
        # Final-action statistics are unchanged by selection alone.
        assert e.regret_get(0,10)==.1 and e.regret_get(0,20)==.9 and e.regret_get(0,30)==0.
        # Real chess histories avoid the artificial equal-history clique of
        # add_node fixtures. Expand two complete layers beyond a root.
        import fow_rust
        actual=fow_rust.EqEngine(*state(seed+30));actual.seed_select_rng(*state(seed+31))
        fen='rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR '+('w' if side else 'b')+' KQkq - 0 1'
        rid=actual.add_root_from_fen(fen);actual.expand_node(rid,side)
        keys,children=actual.node_children(rid)
        for child in children:actual.expand_node(child,side)
        actual.set_kluss_keep_from([rid],0);saved=actual.kluss_keep_snapshot()
        leaf,used,_=actual.select_leaf_with_root_prior(rid,side,keys,[1.]*len(keys),1.)
        assert used and leaf is not None and leaf not in saved
        assert actual.kluss_keep_snapshot()==saved
        reports.append(dict(side=side,legacyRngParity=400,rejected=rejected,counts=dict(counts),
            scopeRestored=True,unrestrictedProposalReached=True,solverStatsUnchanged=True))
    return dict(passed=True,roles=reports)


def fingerprint(seed):
    rows=[]
    for side in (False,True):
        e,r,leaves=tree(seed+int(side),side)
        for leaf in leaves:
            terminals=[e.add_node(side,True,0.,v,30+leaf+i) for i,v in enumerate((.3,-.7))]
            e.link_children(leaf,[40,50],terminals)
        picks=[]
        for i in range(100):
            e.equilibrium_pass_reach_weighted([r],side,[1.])
            picks.append(e.select_leaf(r,bool(i%2)))
        stats={str(info):{str(k):[getattr(e,n)(info,k) for n in
            ('regret_get','last_regret_get','last_strategy_get','visit_count_get','value_sum_get','value_sq_sum_get')]
            for k in keys} for info,keys in [(0,[10,20,30]),(1,[40,50]),(2,[40,50]),(3,[40,50])]}
        rows.append(dict(side=side,stats=stats,picks=picks))
    return dict(passed=True,rows=rows)
