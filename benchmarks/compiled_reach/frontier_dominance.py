"""Certified interior frontier restrictions on a frozen extensive-form game."""
from collections import defaultdict
import math
from pathlib import Path
from statistics import median
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
NATIVE=ROOT/".build/wide-refine-608-mac-v1/fast/native"
sys.path[:0]=[str(NATIVE),str(ROOT)]
import fow_rust
from benchmarks.packed_reach.probe import setup
from benchmarks.submission_composition.study import read,save,sha
from research.sampled_solver.finite import Game


def witnesses(columns):
    surviving={}
    # A weakly dominated witness may itself be dominated. Use a maximal action
    # to certify each elimination so its witness remains available in the solve.
    def dominates(a,b):
        return all(x>=y for x,y in zip(a,b)) and any(x>y for x,y in zip(a,b))
    ordered=sorted(columns,key=lambda key:(-sum(columns[key]),key))
    for key in ordered:
        other=next((a for a in surviving if dominates(columns[a],columns[key])),None)
        if other is None:
            surviving[key]=None
    return {b:next(a for a in surviving if dominates(columns[a],columns[b]))
            for b in columns if b not in surviving}


def restrict(tree):
    original=tree["nodes"]
    nodes=original.copy()
    protected={original[str(i)]["info"] for i in tree["roots"]}
    groups=defaultdict(list)
    for key,row in original.items():
        if row["children"] and row["info"] not in protected:
            groups[row["info"]].append(key)
    removed=0
    for info,ids in groups.items():
        rows=[original[n] for n in ids]
        owner=rows[0]["owner"]
        keys=rows[0]["keys"]
        columns=defaultdict(list)
        for r in rows:
            assert r["owner"]==owner and set(keys)==set(r["keys"])
            for a,c in zip(r["keys"],r["children"]):
                child=original[str(c)]
                if not child["children"]:
                    columns[a].append(child["whiteValue"]*(1 if owner else -1))
        columns={a:v for a,v in columns.items() if len(v)==len(rows)}
        dominated=witnesses(columns)
        if not dominated:
            continue
        for a,b in dominated.items():
            assert b not in dominated and all(x<=y for x,y in zip(columns[a],columns[b])) and columns[a]!=columns[b]
        for n,r in zip(ids,rows):
            keep=[j for j,a in enumerate(r["keys"]) if a not in dominated]
            assert keep
            nodes[n]=dict(r,**{k:[r[k][j] for j in keep] for k in ("keys","children","probabilities")})
        removed+=len(rows)*len(dominated)
    assert all(nodes[str(i)] is original[str(i)] for i in tree["roots"])
    return dict(tree,nodes=nodes),removed


def original_game(tree):
    # The archived top-level gadget can assign exactly zero to a root. Such
    # branches have zero contribution under any original-game best response.
    roots=[];weights=[];nodes={}
    def visit(i):
        key=str(i)
        if key in nodes:
            return
        row=tree["nodes"][key]
        order=sorted(range(len(row["keys"])),key=row["keys"].__getitem__)
        nodes[key]=dict(row,**{k:[row[k][j] for j in order] for k in ("keys","children","probabilities")})
        for child in row["children"]:
            visit(child)
    for root,w in zip(tree["roots"],tree["weights"],strict=True):
        assert math.isfinite(w) and w>=0
        if w:
            roots.append(root);weights.append(w);visit(root)
    return Game(dict(tree,nodes=nodes,roots=roots,weights=weights))


def solve(tree, oracle):
    start=time.perf_counter()
    eng,infos=setup(tree,reverse=False)
    args=tree["roots"],tree["perspective"],tree["weights"]
    begin=time.perf_counter()
    for _ in range(608):
        eng.equilibrium_pass_reach_weighted(*args)
    end=time.perf_counter()
    policy={}
    for info,(owner,keys) in infos.items():
        if str(info) not in oracle.infos:
            continue
        pi=dict(zip(keys,eng.current_strategy(info,keys)))
        policy[str(info)]=[pi.get(a,0.) for a in oracle.infos[str(info)][1]]
        assert abs(sum(policy[str(info)])-1)<1e-9
    return end-begin,end-start,oracle.gap(policy)


def main():
    assert witnesses({1:[1.,2.],2:[2.,1.]})=={}
    assert witnesses({1:[1.,1.],2:[2.,2.],3:[0.,1.]})=={1:2,3:2}
    assert witnesses({1:[1.],2:[1.]})=={}
    pins=read(ROOT/"benchmarks/plans/sketch5-compiled-reach-build-2026-11-14-rc2.json")
    rows=[]
    for index,name in enumerate(pins["cases"]):
        assert pins["hashes"][name]==sha(ROOT/name)
        tree=read(ROOT/name)
        oracle=original_game(tree)
        dt=[];base=[];pruned=[]
        for rep in range(3):
            start=time.perf_counter()
            other,removed=restrict(tree)
            dt.append(time.perf_counter()-start)
            for change in ([True,False] if (index+rep)%2 else [False,True]):
                result=solve(other if change else tree,oracle)
                (pruned if change else base).append(result)
        assert max(r[2] for r in base)==min(r[2] for r in base) and max(r[2] for r in pruned)==min(r[2] for r in pruned)
        b=[median(r[i] for r in base) for i in range(3)];p=[median(r[i] for r in pruned) for i in range(3)]
        rows.append(dict(file=name,hash=sha(ROOT/name),baseline=b,candidate=p,maskSeconds=median(dt),
                         removedEdges=removed,rankingGapDifference=p[2]-b[2],
                         speed=b[0]/p[0],totalSpeed=b[1]/(median(dt)+p[1]),rawBaseline=base,rawCandidate=pruned))
    speed=median(r["speed"] for r in rows);total=median(r["totalSpeed"] for r in rows)
    gap=median(r["rankingGapDifference"] for r in rows);worst=max(r["rankingGapDifference"] for r in rows)
    lib,=Path(fow_rust.__file__).parent.glob("*.so")
    assert sha(lib)==read(ROOT/"results/wide-refine-608-mac-v1/build.json")["builds"]["fast"]["extension"]
    report=dict(protocol=sha(ROOT/"benchmarks/plans/frontier-dominance-2026-11-17-v1.json"),source=sha(Path(__file__)),
                engine=sha(lib),rows=rows,solveSpeed=speed,totalSpeed=total,medianGapDelta=gap,worstGapDelta=worst,
                passed=speed>=1.2 and total>=1 and gap<=0 and worst<=.01)
    save(ROOT/"results/frontier-dominance-2026-11-17-v1.json",report)
    print({k:v for k,v in report.items() if k!="rows"})


if __name__=="__main__":
    main()
