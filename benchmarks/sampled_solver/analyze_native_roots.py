"""Post-hoc saved-policy comparison; no solver or chess execution."""
import argparse
import hashlib
import json
from pathlib import Path
import statistics

ROOT=Path(__file__).resolve().parents[2]


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);a=ap.parse_args()
    hashes={}
    def read(p):
        data=p.read_bytes();hashes[str(p.relative_to(ROOT))]=hashlib.sha256(data).hexdigest();return json.loads(data)
    plan=read(a.plan.resolve());out=ROOT/plan['output'];rows=[]
    for index,spec in enumerate(plan['cases']):
        folder=out/f'case-{index}';tree=read(ROOT/spec['tree']);mapping=read(folder/'native/mapping.json');result=read(folder/'result.json')
        infos=mapping['infos'];sizes={}
        for node in tree['nodes'].values():
            if node['children']:sizes[str(node['info'])]=len(node['keys'])
        offsets={};cursor=0
        for i in infos:offsets[i]=cursor;cursor+=sizes[i]
        root_infos={str(tree['nodes'][str(n)]['info']) for n in tree['roots']}
        assert len(root_infos)==1,'This comparison requires one current root information set'
        info=next(iter(root_infos));start=offsets[info];size=sizes[info]
        keys=tree['nodes'][str(tree['roots'][0])]['keys']
        pairs=[]
        for pair in range(len(spec['seeds'])):
            group={r['sampled']:r for r in result['runs'] if r['mode']=='time' and r['pair']==pair}
            policies={};points={}
            for sampled,run in group.items():
                raw=read(folder/'native'/(run['label']+'.json'));pt=raw['points'][-1]
                policies[sampled]=pt['profile'][start:start+size];points[sampled]=run['points'][-1]
            d,s=policies[False],policies[True]
            di=max(range(size),key=lambda k:(d[k],-k));si=max(range(size),key=lambda k:(s[k],-k))
            pairs.append(dict(pair=pair,denseTopAction=keys[di],sampledTopAction=keys[si],
                sameTopAction=di==si,totalVariation=.5*sum(abs(x-y) for x,y in zip(d,s)),
                denseTopProbability=d[di],sampledTopProbability=s[si],
                denseGap=points[False]['gap'],sampledGap=points[True]['gap']))
        rows.append(dict(index=index,pairs=pairs))
    pairs=[p for row in rows for p in row['pairs']]
    result=dict(postHoc=True,source='Final four-second native average policies on development surrogate games',
        comparisons=rows,pairs=len(pairs),sameTopAction=sum(p['sameTopAction'] for p in pairs),
        medianTotalVariation=statistics.median(p['totalVariation'] for p in pairs),
        maximumTotalVariation=max(p['totalVariation'] for p in pairs),
        limitations=['Top-probability extraction only, not played moves or wins',
                     'Original root gadget and historical actual policies are not compared',
                     'Aggregate outcome change cannot be inferred from a small policy difference'],hashes=hashes)
    with a.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ['comparisons','hashes']}))


if __name__=='__main__':main()
