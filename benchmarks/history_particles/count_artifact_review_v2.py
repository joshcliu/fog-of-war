"""Closed evidence audit: no native execution, sampler rerun or game generation."""
import argparse,hashlib,json,math,statistics,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot


def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def semantic(x):
    y={k:v for k,v in x.items() if k!='elapsed'}
    if 'bridge' in y:y['bridge']={k:v for k,v in y['bridge'].items() if k not in ('scalarCalls','nativeBatches')}
    return y
def placement(fen):
    ranks=[]
    for rank in fen.split()[0].split('/'):
        row=[]
        for char in rank:
            if char.isdigit():row.extend('-'*int(char))
            elif char!='~':row.append(char)
        assert len(row)==8;ranks.append(''.join(row))
    return ''.join(reversed(ranks))
def category(char):return '.' if char=='-' else char.lower()


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',required=True,type=Path);a=p.parse_args()
    own=read(a.plan);out=ROOT/own['output'];out.mkdir(exist_ok=False)
    with compute_slot(own['id']):
        for f,h in own['hashes'].items():assert sha(ROOT/f)==h,f
        plan=read(ROOT/own['studyProtocol']);base=ROOT/plan['output']
        before=read(base/'inputs-before.json');after=read(base/'inputs-after.json')
        assert before==after==plan['hashes']
        for f,h in before.items():assert sha(ROOT/f)==h,f
        assert read(base/'terminal.json')['provenancePassed'] and not (base/'failure.json').exists()
        assert read(base/'contracts.json')['passed'] and read(base/'native-contracts.json')['passed']
        assert sha(base/'history_count.so')==read(base/'build.json')['librarySha256']
        results={r['id']:r for r in read(base/'results.json')};assert len(results)==120
        gate=read(base/'gate.json');aggregates={a:[] for a in ('uniform','old','count')}
        files={};paths=weights=0;ratios=[]
        for job in plan['jobs']:
            folder=ROOT/job['folder'];q=read(folder/'query.json');row=results[job['id']]
            truth=read(ROOT/plan['truthReplays'][job['case']])['frames'][job['ply']]['board']
            hidden=[i for i,c in enumerate(q['observations'][-1]) if c=='?']
            fixed={arm:read(folder/('fixed-'+arm+'.json')) for arm in ('old','count')}
            assert semantic(fixed['old'])==semantic(fixed['count'])
            ratios.append(row['runs']['fixed-old']['seconds']/row['runs']['fixed-count']['seconds'])
            for key,record in row['runs'].items():
                path=folder/(key+'.json');files[str(path.relative_to(ROOT))]=sha(path);x=read(path)
                assert record['passed'] and record['state']==x['state']
                assert len(x['histories'])==record['histories'];paths+=len(x['histories'])
                if x['state']!='complete':assert not x['histories']
                assert len({h['pathId'] for h in x['histories']})==record['distinctHistories']
                if x['histories']:assert abs(math.fsum(h['weight'] for h in x['histories'])-1)<1e-9
                if key.startswith('wall-'):
                    assert record['seconds']<=3.5 and record['maxSliceSeconds']<=.55
                if 'bridge' in x:
                    for bg,g in zip(x['bridge']['generations'],x['generations']):
                        logs=[]
                        for v in bg['rows']:
                            w=math.log(v['parentWeight'])+v['logP']-v['logQ']+math.log(v['childPotential']/v['parentPotential'])
                            assert abs(w-v['unnormalizedLogWeight'])<1e-9;logs.append(w)
                        assert len(logs)==g['survivors']
                        assert len(logs)==len(g.get('normalizedBeforeResampling',[]))
                        if logs:
                            raw=[math.exp(v-max(logs)) for v in logs];total=math.fsum(raw)
                            assert all(abs(v/total-w)<1e-9 for v,w in zip(raw,g['normalizedBeforeResampling']))
                            weights+=len(raw)
                boards=[(placement(h['fen']),h['weight']) for h in x['histories']]
                errors=[];occupied=[];empty=[]
                for sq in hidden:
                    probs={s:0. for s in '.pnbrqk'}
                    if boards:
                        for b,w in boards:probs[category(b[sq])]+=w
                    else:probs={s:1/7 for s in probs}
                    actual=category(truth[sq]);loss=math.fsum((v-float(s==actual))**2 for s,v in probs.items())
                    errors.append(loss);(empty if actual=='.' else occupied).append(loss)
                for name,values in [('hiddenBrier',errors),('occupiedBrier',occupied),('emptyBrier',empty)]:
                    assert (record[name] is None and not values) or abs(record[name]-statistics.mean(values))<1e-10
                if key.startswith('wall-'):aggregates[key[5:]].append((job['ply'],record))
        med=statistics.median(ratios);assert abs(med-gate['medianFixedWorkSpeedup'])<1e-12
        for arm,rows in aggregates.items():
            a=gate['aggregates'][arm]
            assert len(rows)==120
            assert a['counts']=={s:sum(r['state']==s for _,r in rows) for s in ('complete','exhausted','running')}
            assert a['lateComplete']==sum(ply==48 and r['state']=='complete' for ply,r in rows)
            for metric in ('hiddenBrier','occupiedBrier','emptyBrier'):
                assert abs(a[metric]-statistics.mean(r[metric] for _,r in rows if r[metric] is not None))<1e-12
        u=gate['aggregates']['uniform'];c=gate['aggregates']['count'];o=gate['aggregates']['old']
        accel=med>=2 and c['counts']['complete']>=o['counts']['complete']+6
        infer=(c['counts']['complete']>=u['counts']['complete']+6 and c['lateComplete']>=1 and
               c['hiddenBrier']<=.95*u['hiddenBrier'] and c['occupiedBrier']<=u['occupiedBrier'] and c['emptyBrier']<=u['emptyBrier'])
        assert gate['accelerationGate']==accel and gate['inferenceGate']==infer
        (out/'artifact-hashes.json').write_text(json.dumps(files,indent=2)+'\n')
        (out/'review.json').write_text(json.dumps(dict(passed=True,inputPins=len(before),exports=len(files),
            pathRecords=paths,weightEntries=weights,independentHiddenSquareMetrics=True,exactFixedWorkParity=True,
            accelerationGate=accel,inferenceGate=infer,medianSpeedup=med,nativeExecuted=False,
            samplerRerun=False,playingGames=0),indent=2)+'\n')
        print((out/'review.json').read_text())


if __name__=='__main__':main()
