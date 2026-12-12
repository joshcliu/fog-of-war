"""Pure saved-graph census; no bot execution and no speed/strength claim."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import statistics


def inspect(tree):
    nodes={int(k):v for k,v in tree['nodes'].items()};roots=tree['roots'];seen={};parents={}
    def visit(n,w,b):
        assert n not in seen,'Overlapping history occurrences'
        row=nodes[n];seen[n]=(w,b)
        if not row['children']:return
        assert len(row['children'])==len(row['probabilities'])==len(row['keys'])
        assert all(math.isfinite(p) and p>=0 for p in row['probabilities'])
        assert math.isclose(math.fsum(row['probabilities']),1.,abs_tol=1e-10)
        for child,p in zip(row['children'],row['probabilities']):
            assert child not in parents;parents[child]=(n,p)
            visit(child,w and p>0 if row['owner'] else w,b if row['owner'] else b and p>0)
    for n in roots:visit(n,True,True)
    assert set(seen)==set(nodes)
    # Independently walk each ancestry instead of trusting the recursive state.
    for n,observed in seen.items():
        expected={True:True,False:True};v=n
        while v in parents:
            parent,p=parents[v];expected[nodes[parent]['owner']] &= p>0;v=parent
        assert v in roots and observed==(expected[True],expected[False])
    counts=Counter(seen.values());expanded=[n for n,r in nodes.items() if r['children']]
    both=sum(not any(seen[n]) for n in nodes);expanded_both=sum(not any(seen[n]) for n in expanded)
    return dict(nodes=len(nodes),expanded=len(expanded),bothZero=both,bothZeroFraction=both/len(nodes),
        expandedBothZero=expanded_both,expandedBothZeroFraction=expanded_both/len(expanded),
        whiteUpdateVisits=sum(b for w,b in seen.values()),blackUpdateVisits=sum(w for w,b in seen.values()),
        exactSupportCounts={str(k):v for k,v in counts.items()},ancestryOracleAgreed=True)


def main():
    a=argparse.ArgumentParser();a.add_argument('--plan',type=Path,required=True);args=a.parse_args()
    p=json.loads(args.plan.read_text());rows=[]
    for f in p['inputs']:
        raw=Path(f).read_bytes();assert hashlib.sha256(raw).hexdigest()==p['hashes'][f]
        rows.append(dict(path=f,**inspect(json.loads(raw))))
    median=statistics.median(r['bothZeroFraction'] for r in rows)
    result=dict(cases=rows,medianBothZeroFraction=median,totalNodes=sum(r['nodes'] for r in rows),
        totalBothZero=sum(r['bothZero'] for r in rows),qualifiesFurtherMechanics=median>=.25,
        noBotExecuted=True,noTimingClaim=True,noStrengthClaim=True,limitations=p['limitations'])
    with Path(p['output']).open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
