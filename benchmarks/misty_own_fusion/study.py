"""Isolated Mac own-event fusion with support parity and matched replay checks."""
import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_belief_capacity.build import unpack


def read(path): return json.loads(Path(path).read_text())


def extract(plan, output):
    dest=output/'private';dest.mkdir()
    hashes={}
    for i, spec in enumerate(plan['streams']):
        replay=read(ROOT/spec['replay']); wires=replay['protocol']['events']
        obs={};moves={};clocks={}
        for event in wires:
            if event['side'] != spec['side']: continue
            text=event['text'];ply=event['ply']
            if event['direction']=='input':
                if len(text)==64 and not set(text)-set('?-PNBRQKpnbrqk'):
                    assert ply not in obs;obs[ply]=text
                else:
                    try: value=float(text)
                    except ValueError: continue
                    assert ply not in clocks;clocks[ply]=value
            elif text.startswith('move '):
                assert ply not in moves;moves[ply]=text.split()[1]
        stop=min(plan['maxPly'], max(clocks))
        events=[]
        for ply in range(stop+1):
            assert ply in obs
            row=dict(observation=obs[ply])
            if ply-1 in moves: row['ownMove']=moves[ply-1]
            if ply in clocks: row['clock']=clocks[ply]
            events.append(row)
        value=dict(id=spec['id'],side=spec['side'],seed=spec['seed'],increment=2.,
            events=events,development=spec['development'])
        path=dest/f'{i}.json';save(path,value);hashes[str(i)]=sha(path)
    save(output/'private-manifest.json', hashes)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    args=parser.parse_args();plan=read(args.plan)
    with locked_job(args.plan) as job:
        extract(plan, job.out)
        command=[job.runtime['pythonPath'],ROOT/'benchmarks/misty_own_fusion/build.py','--plan',args.plan.resolve()]
        job.run('prepare',command,60)
        crate=ROOT/plan['build']/'crate'
        maturin=Path(job.runtime['pythonPath']).parent/'maturin'
        job.run('build',[maturin,'build','--release','--locked','--offline',
            '--interpreter',job.runtime['pythonPath'],'--out',ROOT/plan['build']/'wheels'],1200,cwd=crate)
        unpack(ROOT/plan['build'])
        native={str(p):sha(p) for p in (ROOT/plan['build']/'native').rglob('*') if p.is_file()}
        save(job.out/'native-manifest.json',dict(nativeHashes=native, changedFiles=['src/bounded.rs'],
            sourceHashes={str(p.relative_to(crate)):sha(p) for p in crate.rglob('*')
                if p.is_file() and 'target' not in p.relative_to(crate).parts},
            parentManifestSha256=sha(ROOT/plan['manifest']),defaultCapacity=262144,candidateCapacity=262144,defaultEnabled=False))
        def probe(label,index,arm,parity=False):
            for path,digest in native.items():assert sha(path)==digest
            folder=job.out/label
            cmd=[job.runtime['pythonPath'],ROOT/'benchmarks/misty_own_fusion/probe.py',
                '--plan',args.plan.resolve(),'--index',index,'--arm',arm,'--output',folder]
            if parity: cmd.append('--parity')
            job.run(label,cmd,plan['processSeconds'])
            for path,digest in native.items():assert sha(path)==digest
            return read(folder/'result.json')
        structure=[]
        for arm in ('parent','off','fused'):
            folder=job.out/('structural-'+arm)
            job.run('structural-'+arm,[job.runtime['pythonPath'],ROOT/'benchmarks/misty_own_fusion/structural.py',
                '--plan',args.plan.resolve(),'--arm',arm,'--output',folder],240)
            structure.append(read(folder/'result.json'))
        assert len({r['supportSha256'] for r in structure})==1
        save(job.out/'structural-gate.json',dict(passed=True,results=structure))
        for i in (0,1):
            group=[probe(f'parity-{i}-{arm}',i,arm,True) for arm in ('parent','off','fused')]
            assert group[0]['fingerprint']==group[1]['fingerprint']==group[2]['fingerprint']
        results=[]
        for repeat in range(2):
            for i,stream in enumerate(plan['streams']):
                order=('parent','fused') if (i+repeat)%2==0 else ('fused','parent')
                pair={arm:probe(f'replay-{repeat}-{i}-{arm}',i,arm) for arm in order}
                assert pair['parent']['turns']==pair['fused']['turns']
                results.append(dict(repeat=repeat,index=i,**pair))
                job.record(completedComparisons=len(results));save(job.out/'comparisons.json',results)
                print(json.dumps({k:v for k,v in pair.items()},default=str),flush=True)
        held=[r for r in results if not r['parent']['development']]
        improved=[i for i in range(1,len(plan['streams'])) if all(
            r['fused']['unavailable']<r['parent']['unavailable'] for r in held if r['index']==i)]
        checks=dict(parity=True,integrity=True,
            fusionActivated=all(r['fused']['fusedAttempts']>0 for r in held),
            improvedAtLeastTwoHeldoutStreams=len(improved)>=2,
            noAggregateAvailabilityRegression=all(sum(r['fused']['unavailable'] for r in held if r['repeat']==rep)
                <=sum(r['parent']['unavailable'] for r in held if r['repeat']==rep) for rep in range(2)),
            noAggregateFinishedEmptyRegression=all(sum(r['fused']['finishedEmpty'] for r in held if r['repeat']==rep)
                <=sum(r['parent']['finishedEmpty'] for r in held if r['repeat']==rep) for rep in range(2)))
        gate=dict(passed=all(checks.values()),checks=checks,improvedStreams=improved,comparisons=results,
            sourcePins=len(plan['hashes']),protocolSha256=sha(args.plan),searchExecuted=False,
            newGames=0,strengthEvidence=False,linuxValidated=False,
            next='If passed, separate full-controller safety protocol. Otherwise retain failure; no games or trace rerolls.')
        save(job.out/'gate.json',gate);job.record(mechanismGatePassed=gate['passed'])


if __name__=='__main__':main()
