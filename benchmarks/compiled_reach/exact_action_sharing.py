"""Compute identical payoff columns once while retaining each original legal move."""
from collections import defaultdict
from pathlib import Path
import random
from statistics import median
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compiled_reach.exact_subtree_sharing import compile_graph, run
from benchmarks.submission_composition.study import read, save, sha


def compress(nodes):
    by_info=defaultdict(list)
    for n in nodes:
        if n[0]=="decision":
            by_info[n[1]].append(n)
    groups={}
    for info,rows in by_info.items():
        actions=[a for a,c in rows[0][3]]
        signatures=defaultdict(list)
        for j,a in enumerate(actions):
            leaves=[]
            for row in rows:
                move,c=row[3][j]
                assert move==a
                if nodes[c][0]!="payoff":
                    break
                leaves.append(nodes[c][1])
            key=("leaf",tuple(leaves)) if len(leaves)==len(rows) else ("single",a)
            signatures[key].append(a)
        groups[info]=list(signatures.values())
    folded=[]
    for n in nodes:
        if n[0]!="decision":
            folded.append(n)
            continue
        edges=dict(n[3])
        folded.append((*n[:3],[(g[0],edges[g[0]]) for g in groups[n[1]]]))
    return folded,groups


def inspect(g,seed):
    full,roots=compile_graph(g,False)
    smaller,groups=compress(full)
    rand=random.Random(seed)
    max_error=0.
    for mode in ("uniform","pure","mixed"):
        strategy={};folded={}
        for info,sets in sorted(groups.items()):
            actions=sorted(a for s in sets for a in s)
            p=[1.]*len(actions)
            if mode=="pure":
                chosen=rand.choice(actions)
                p=[float(chosen==a) for a in actions]
            if mode=="mixed":
                p=[rand.random()+.01 for a in actions]
            strategy[info]=dict(zip(actions,[v/sum(p) for v in p]))
            folded[info]={s[0]:sum(strategy[info][a] for a in s) for s in sets}
        v1,s1=run((full,roots),g,strategy);v2,s2=run((smaller,roots),g,folded)
        restored={(info,a):s2[info,s[0]] for info,sets in groups.items() for s in sets for a in s}
        assert s1.keys()==restored.keys()
        diff=[abs(x-y) for x,y in zip(v1,v2)]+[abs(x-y) for k in s1 for x,y in zip(s1[k],restored[k])]
        max_error=max(max_error,max(diff))
    assert max_error<1e-9
    def size(nodes):
        return sum(len(n[3]) for n in nodes if n[0]=="decision")
    total=size(full);unique=size(smaller)
    return dict(internalEdges=total,groupedEdges=unique,saving=1-unique/total,maxAbsError=max_error)


def main():
    def n(info,keys,children,value=None):
        return dict(info=info,owner=True,keys=keys,children=children,whiteValue=value)
    g=dict(nodes={"0":n(0,[1,2,3],[2,3,4]),"1":n(0,[3,2,1],[2,4,4]),
                  "2":n(1,[],[],-.2),"3":n(1,[],[],-.2),"4":n(1,[],[],.75)},
           roots=[0,1],weights=[.11,.89],perspective=True)
    fixture=inspect(g,661117411)
    assert fixture["internalEdges"]==6 and fixture["groupedEdges"]==4
    frozen=read(ROOT/"benchmarks/plans/sketch5-compiled-reach-build-2026-11-14-rc2.json")
    cases=[]
    for i,name in enumerate(frozen["cases"]):
        digest=sha(ROOT/name)
        assert frozen["hashes"][name]==digest
        cases.append(dict(graph=name,sha256=digest,**inspect(read(ROOT/name),661117411+i)))
    saving=median(r["saving"] for r in cases)
    plan=ROOT/"benchmarks/plans/exact-action-sharing-2026-11-17-v1.json"
    review=dict(source=sha(Path(__file__)),reference=sha(Path(__file__).with_name("exact_subtree_sharing.py")),
                protocol=sha(plan),fixture=fixture,cases=cases,medianInternalEdgeSaving=saving,passed=saving>=.2)
    save(ROOT/"results/exact-action-sharing-2026-11-17-v1.json",review)
    print(saving,[round(r["saving"],4) for r in cases],review["passed"])


if __name__=="__main__":
    main()
