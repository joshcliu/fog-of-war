"""Exact bottom-up subtree classes and reach-weighted solver updates on a frozen tree."""
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
import random
from statistics import median
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.submission_composition.study import read,save,sha

PLAN=ROOT/"benchmarks/plans/exact-subtree-sharing-2026-11-17-v1.json"


def compile_graph(g, merge):
    classes={}
    nodes=[]
    def visit(i):
        n=g["nodes"][str(i)]
        if n["children"]:
            assert len(n["children"])==len(n["keys"])==len(set(n["keys"]))
            edges=tuple(sorted((key,visit(child)) for key,child in zip(n["keys"],n["children"])))
            key=("decision",n["info"],n["owner"],edges)
        else:
            key=("payoff",float(n["whiteValue"]))
        if merge and key in classes:
            return classes[key]
        label=len(nodes)
        nodes.append(key)
        classes[key]=label
        return label
    roots=[visit(i) for i in g["roots"]]
    return nodes,roots


def run(graph, g, strategy):
    nodes,roots=graph
    values=[]
    for node in nodes:
        if node[0]=="payoff":
            values.append(node[1])
        else:
            _,info,owner,edges=node
            values.append(sum(strategy[info][a]*values[c] for a,c in edges))
    reach=[[0.,0.] for _ in nodes]
    visits=[0]*len(nodes)
    for root,w in zip(roots,g["weights"],strict=True):
        # Current native solver puts hidden-world weights in the other side's reach.
        reach[root][0]+=1. if g["perspective"] else w
        reach[root][1]+=w if g["perspective"] else 1.
        visits[root]+=1
    stats=defaultdict(lambda:[0.,0.,0.,0.])
    for i in reversed(range(len(nodes))):
        node=nodes[i]
        if node[0]=="payoff":
            continue
        _,info,white,edges=node
        actor=0 if white else 1
        for a,c in edges:
            st=stats[info,a]
            sign=1 if white else -1
            cv=values[c]
            st[0]+=reach[i][1-actor]*sign*(cv-values[i])
            st[1]+=visits[i]
            st[2]+=visits[i]*sign*cv
            st[3]+=visits[i]*cv*cv
            reach[c][actor]+=reach[i][actor]*strategy[info][a]
            reach[c][1-actor]+=reach[i][1-actor]
            visits[c]+=visits[i]
    return [values[i] for i in roots],stats


def inspect(g, seed):
    tree=compile_graph(g,False)
    dag=compile_graph(g,True)
    menus={}
    for n in tree[0]:
        if n[0]=="decision":
            keys=[a for a,c in n[3]]
            assert n[1] not in menus or menus[n[1]]==keys
            menus[n[1]]=keys
    rng=random.Random(seed)
    errors=[]
    for mode in ("uniform","pure","mixed"):
        policy={}
        for info,menu in menus.items():
            w=[1.]*len(menu)
            if mode=="pure":
                picked=rng.randrange(len(menu));w=[float(i==picked) for i in range(len(menu))]
            if mode=="mixed":
                w=[rng.random()+.01 for _ in menu]
            policy[info]={a:x/sum(w) for a,x in zip(menu,w)}
        v1,s1=run(tree,g,policy);v2,s2=run(dag,g,policy)
        assert s1.keys()==s2.keys()
        err=max([abs(x-y) for x,y in zip(v1,v2)] +
                [abs(x-y) for key in s1 for x,y in zip(s1[key],s2[key])])
        assert err<1e-9,err
        errors.append(err)
    def size(graph):
        ns,rs=graph
        return dict(nodes=len(ns),internal=sum(n[0]=="decision" for n in ns),
                    edges=sum(len(n[3]) for n in ns if n[0]=="decision"),distinctRootClasses=len(set(rs)))
    orig=size(tree);compressed=size(dag)
    return dict(tree=orig,dag=compressed,edgeSaving=1-compressed["edges"]/orig["edges"],maxAbsError=max(errors))


def main():
    def n(info,who,keys,children,value=None):
        return dict(info=info,owner=who,keys=keys,children=children,whiteValue=value)
    # Roots are different, but a hidden downstream continuation has the same
    # actions and payoffs in a different order, reached with unequal weights.
    fixture=dict(nodes={"0":n(0,True,[5,8],[2,4]),"1":n(0,True,[8,5],[5,3]),
                        "2":n(1,False,[1,2],[4,5]),"3":n(1,False,[2,1],[5,4]),
                        "4":n(2,True,[],[],-.2),"5":n(3,True,[],[],.75)},
                 roots=[0,1],weights=[.1,.9],perspective=True)
    test=inspect(fixture,661117300)
    assert test["dag"]["edges"]<test["tree"]["edges"]
    fixed=read(ROOT/"benchmarks/plans/sketch5-compiled-reach-build-2026-11-14-rc2.json")
    rows=[]
    for i,f in enumerate(fixed["cases"]):
        assert sha(ROOT/f)==fixed["hashes"][f]
        rows.append(dict(file=f,sha256=sha(ROOT/f),**inspect(read(ROOT/f),661117301+i)))
    assert len(rows)==8
    saving=median(r["edgeSaving"] for r in rows)
    r=dict(protocol=sha(PLAN),source=sha(Path(__file__)),fixture=test,cases=rows,
           medianInternalEdgeSaving=saving,passed=saving>=.20)
    save(ROOT/"results/exact-subtree-sharing-2026-11-17-v1.json",r)
    print(saving,[round(v["edgeSaving"],4) for v in rows],r["passed"])


if __name__=="__main__":
    main()
