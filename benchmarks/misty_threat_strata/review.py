"""Independent arithmetic/provenance review of the sealed sampler diagnostic."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import statistics


def read(path): return json.loads(Path(path).read_text())
def digest(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    assert not a.output.exists()
    plan=read(a.plan);base=Path(plan['output']);gate=read(base/'gate.json')
    for file,value in plan['hashes'].items():assert digest(file)==value,file
    assert read(base/'protocol.json')==plan
    seal=read(base/'private-seal.json');audits=[]
    for index,spec in enumerate(plan['cases']):
        folder=base/spec['id'];result=read(folder/'result.json')
        assert result==gate['cases'][index]
        if not result.get('eligible'):continue
        feature=read(seal['cases'][index]['path'])
        assert digest(seal['cases'][index]['path'])==seal['cases'][index]['sha256']
        oracle=read(folder/'oracle.json');samples=read(folder/'samples.json')
        assert digest(folder/'oracle.json')==result['oracleSha256']
        assert digest(folder/'samples.json')==result['samplesSha256']
        fens,actions,table=oracle['privateWorlds'],oracle['actions'],oracle['risk']
        n=len(fens);assert len(set(fens))==n==spec['expectedWorlds']
        metrics=[json.loads(line) for line in Path(spec['metrics']).read_text().splitlines()]
        logged=next(row for row in metrics if row['ply']==spec['ply'])
        assert set(logged['roots'])<=set(fens)
        assert actions==sorted(logged['kingGuard']['counts'])
        if n<=1000:
            assert {a:[n,sum(row[j] for row in table)] for j,a in enumerate(actions)}==logged['kingGuard']['counts']
        means=[statistics.mean(row[j] for row in table) for j in range(len(actions))]
        variable=[j for j,mean in enumerate(means) if 0<mean<1]
        errors={arm:[] for arm in ('candidate','uniform')};missed={arm:0 for arm in errors}
        for rep,s in enumerate(samples):
            seed=plan['seed']+1000*index+rep;assert seed==s['seed']
            pool=random.Random(seed).sample(range(n),min(256,n//32*32))
            assert pool==s['proposal']
            m=len(pool);counts=[sum(table[i][j] for i in pool) for j in range(len(actions))]
            columns=sorted(range(len(actions)),key=lambda j:(-counts[j]*(m-counts[j]),actions[j]))
            ranked=sorted(range(m),key=lambda i:(tuple(table[pool[i]][j] for j in columns),pool[i]))
            groups=[ranked[i:i+m//32] for i in range(0,m,m//32)]
            if s['completed']:
                assert groups==s['groups'] and s['scoredWorlds']==m
                rng=random.Random(seed+10000000)
                selected=[pool[rng.choice(g)] for g in groups];rng.shuffle(selected)
            else:
                assert s['groups'] is None
                selected=random.Random(seed+10000000).sample(pool,32)
            uniform=random.Random(seed+10000000).sample(pool,32)
            assert selected==s['selected'] and uniform==s['uniformIndices']
            for arm,indices in [('candidate',selected),('uniform',uniform)]:
                assert len(set(indices))==32 and set(indices)<=set(pool)
                estimates=[statistics.mean(table[i][j] for i in indices) for j in variable]
                mse=statistics.mean((v-means[j])**2 for v,j in zip(estimates,variable))
                assert abs(mse-s[arm]['mse'])<1e-15
                count=sum(v==0 for v in estimates);assert count==s[arm]['missedThreats']
                errors[arm].append(mse);missed[arm]+=count
        assert len(samples)==plan['replicates']
        errors={arm:statistics.mean(values) for arm,values in errors.items()}
        ratio=errors['candidate']/errors['uniform'];assert abs(ratio-result['ratio'])<1e-12
        assert missed==result['missedThreats']
        audits.append(dict(id=spec['id'],ratio=ratio,missedThreats=missed,
                           samples=len(samples),worlds=n,loggedExactCountsMatched=n<=1000))
    ratio=statistics.mean(c['ratio'] for c in audits)
    assert abs(ratio-gate['meanMseRatio'])<1e-12
    summary=dict(passed=True,reviewer='Separate recomputation without importing sampler/study',
                 planSha256=digest(a.plan),pins=len(plan['hashes']),gatePassed=gate['passed'],
                 meanMseRatio=ratio,cases=audits,
                 warning='Risk-frequency MSE improved; rare-threat misses are not monotonically reduced. No CFR value or match-strength result.',
                 strengthEvidence=False,newGames=0)
    a.output.write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps({k:v for k,v in summary.items() if k!='cases'}))


if __name__=='__main__':main()
