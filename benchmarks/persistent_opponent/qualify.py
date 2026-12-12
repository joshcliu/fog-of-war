"""Enumerate terminal paths independently for two opponent decisions in one line."""
from pathlib import Path
import argparse
import math
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.misty_counterfactual_repair.checks import Node,policy,exact_regrets,instantiate,close,native_oracle_checks
from benchmarks.submission_composition.study import read,save


def value(n, strategy):
    if n.value is not None:
        return n.value
    return sum(strategy[n.info][a]*value(child,strategy) for a,child in n.children.items())


def modeled(keys,white,table):
    flip=0 if white else 56
    raw=[table[((k & 63)^flip)+64*(((k>>6)&63)^flip)] for k in keys]
    return {k:.95*q/sum(raw)+.05/len(keys) for k,q in zip(keys, raw)}


def verify(native,odds,seed):
    cases=0;independent_redraw_difference=[]
    for side in (False,True):
        sign=1. if side else -1.
        roots=[]
        for price in (.7,-.8):
            leaf=lambda v:Node(value=v*sign)
            # Two consecutive opponent decisions, separated by one of our
            # decisions, expose accidental independent type draws per node.
            later=Node(not side,3,{310:leaf(price),582:leaf(-price)})
            ours=Node(side,2,{120:later,740:leaf(.35)})
            earlier=Node(not side,1,{411:ours,1630:leaf(-.3)})
            roots.append(Node(side,0,{720:earlier,1007:leaf(.13)}))
        model,indices,infos=instantiate(roots,seed+int(side))
        weights=[.3,.7]
        for i,(_,keys) in infos.items():
            model.seed_regret(i,keys[0],.83)
            model.seed_regret(i,keys[1],.17)
        for _ in range(6):
            free=policy(model,infos)
            fixed={i:(d if infos[i][0]==side else modeled(list(d),not side,odds)) for i,d in free.items()}
            redrawn={i:{k:(p+fixed[i][k])/2 for k,p in d.items()} for i,d in free.items()}
            for j,(root,idx) in enumerate(zip(roots,indices)):
                avg=lambda n:sign*(value(n,free)+value(n,fixed))/2
                close(model.root_node_values([idx],side)[0],avg(root))
                children=dict(model.root_child_values([idx],side)[0])
                for k,child in root.children.items():
                    close(children[k],avg(child))
                independent_redraw_difference.append(abs(avg(root)-sign*value(root,redrawn)))
            free_delta=exact_regrets(roots,weights,side,free,infos)
            fixed_delta=exact_regrets(roots,weights,side,fixed,infos)
            model.equilibrium_pass_reach_weighted(indices,side,weights)
            for i,(owner,keys) in infos.items():
                for key in keys:
                    expected=(free_delta[i][key]+(fixed_delta[i][key] if owner==side else 0.))/2
                    close(model.last_regret_get(i,key),expected)
                    cases+=1
    assert max(independent_redraw_difference)>1e-4 and native.EqEngine.root_opponent_type_passes()==12
    return dict(regretComparisons=cases,maxDifferenceFromIndependentRedraw=max(independent_redraw_difference),passes=12)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("native",type=Path);p.add_argument("mode",choices=["parent","off","on"])
    p.add_argument("odds",type=Path);p.add_argument("out",type=Path)
    a=p.parse_args();sys.path.insert(0,str(a.native.resolve()))
    import fow_rust
    if a.mode=="on":
        fow_rust.EqEngine.enable_root_opponent_type()
        result=verify(fow_rust,read(a.odds),217116001)
    else:
        result=native_oracle_checks(217116001)
    save(a.out,result)
