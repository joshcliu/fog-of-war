"""Passive native-study audit: hashes, fixtures, policies, work and decision gates."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from research.sampled_solver.finite import Game
from research.sampled_solver import kuhn


def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def unpack(game,flat):
    assert len(flat)==sum(len(k) for _,k in game.infos.values())
    p={};at=0
    for i,(_,keys) in game.infos.items():
        row=flat[at:at+len(keys)];at+=len(keys)
        assert all(math.isfinite(v) and v>=0 for v in row) and abs(sum(row)-1.)<1e-10
        p[i]=row
    return p


def check_graph(game,path):
    tokens=path.read_text().split();it=iter(tokens)
    assert next(it)=='FOGCFR1';nn,ni,nr=[int(next(it)) for _ in range(3)]
    assert (nn,ni,nr)==(len(game.nodes),len(game.infos),len(game.roots))
    infos=list(game.infos);nodes=sorted(game.nodes);node_index={n:j for j,n in enumerate(nodes)}
    for i in infos:
        side,k=game.infos[i];assert (int(next(it)),int(next(it)))==(int(side),len(k))
    for n in nodes:
        row=game.nodes[n];i,degree,value=int(next(it)),int(next(it)),float(next(it))
        assert degree==len(row['children'])
        if degree:
            assert infos[i]==str(row['info']) and value==0.
            assert [int(next(it)) for _ in range(degree)]==[node_index[c] for c in row['children']]
        else:assert i==-1 and value==row['whiteValue']
    for n,w in zip(game.roots,game.weights):assert int(next(it))==node_index[n] and float(next(it))==w
    assert list(it)==[]


def check_run(game,run,raw):
    for key in ['sampled','seed','instrumented','loadSeconds']:
        assert run[key]==raw[key]
    assert len(run['points'])==len(raw['points'])
    for pt,original in zip(run['points'],raw['points']):
        assert all(pt[k]==v for k,v in original.items())
        profile=unpack(game,pt['profile'])
        assert abs(game.gap(profile)-pt['gap'])<1e-10
        assert abs(game.value(profile)-pt['whiteValue'])<1e-10
        assert pt['rounds']>0 and pt['playerPasses']==[pt['rounds']]*2
        assert pt['solveSeconds']>0 and pt['readoutSeconds']>=0
        if run['mode']=='work':
            limit=2*max(game.root_sizes if run['sampled'] else [len(game.nodes)])
            assert pt['target']<=pt['visits']<pt['target']+limit
        else:assert pt['solveSeconds']>=pt['target']
        if not run['sampled']:assert pt['visits']==2*len(game.nodes)*pt['rounds']
        if not run['instrumented']:
            assert pt['policySeconds']==pt['traversalSeconds']==pt['commitSeconds']==0.
        else:
            assert all(pt[k]>=0 for k in ['policySeconds','traversalSeconds','commitSeconds'])
            assert sum(pt[k] for k in ['policySeconds','traversalSeconds','commitSeconds'])<=pt['solveSeconds']+.01


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);a=ap.parse_args()
    p=read(a.plan);out=ROOT/p['output'];terminal=read(out/'terminal.json');manifest=read(out/'manifest.json')
    assert read(out/'protocol.json')==p and manifest['protocolSha256']==sha(a.plan)
    before=read(out/'inputs-before.json');assert before==read(out/'inputs-after.json')==manifest['hashes']
    assert all(sha(ROOT/f)==h==before[f] for f,h in p['hashes'].items())
    binaries=read(out/'binaries-after.json')
    if (out/'binaries-before.json').exists():assert binaries==read(out/'binaries-before.json')
    remote_root=Path('/mnt/md0/jcliu/fog-of-war')
    for path,h in binaries.items():assert sha(ROOT/Path(path).relative_to(remote_root))==h
    job=next(j for j in read(ROOT/'results/remote-status.json')['jobs'] if j['id']==p['id'])
    assert job['status'] in ['completed','failed'] and not job['processPresent']
    hw=read(out/'hardware.json');lanes=hw['lanes'];assert hw['actualWorkers']==len(lanes)==8
    assert len({c for lane in lanes for c in lane})==sum(map(len,lanes))
    executions=[]
    for folder in sorted(out.iterdir()):
        f=folder/'execution.json'
        if folder.is_dir() and f.exists():
            e=read(f);assert e['cpus']==lanes[e['lane']]
            assert e['command'][:3]==['taskset','-c',','.join(map(str,e['cpus']))]
            executions.append(dict(folder=folder.name,**e))
    if terminal['failed']:
        result=dict(artifactAuditPassed=True,studyCompleted=False,terminal=terminal,
                    sourcePins=len(p['hashes']),remotePins=len(before),unchangedBinaries=len(binaries),
                    failure=read(out/'failure.json'),executions=executions)
    else:
        assert job['exitCode']==0 and read(out/'progress.json')['status']=='completed'
        assert len(executions)==12 and all(e['returncode']==0 and not e['timedOut'] for e in executions)
        for kind,flags in p['buildFlags'].items():
            e=read(out/f'build-{kind}/execution.json')
            assert e['command'][4:4+len(flags)]==flags
            assert not (out/f'build-{kind}/stderr.txt').read_text().strip()
        poker=Game(kuhn.tree());max_trajectory=0.;max_raw=0.;max_kuhn=0.
        for kind in ['release','sanitized']:
            folder=out/f'contracts-{kind}';r=read(folder/'result.json');assert r['passed']
            assert set(r['negativeControls'])=={'cycle','action-shape','recall'}
            assert len(r['audits'])==3 and len(r['runs'])==5
            for index,audit in enumerate(r['audits']):
                ar=audit['arithmetic'];assert ar['passed'] and ar['exhaustiveExpectation'] and ar['maxError']<1e-9
                max_raw=max(max_raw,ar['maxError'])
                for tag,tr in zip(['dense','sampled'],audit['trajectories']):
                    assert tr['passed'] and tr['maxError']<1e-8 and tr['passes']==2*p['trajectoryRounds']
                    max_trajectory=max(max_trajectory,tr['maxError'])
                    got=read(folder/f'fixture-{index}/trajectory-{tag}.json')
                    want=read(folder/f'fixture-{index}/trajectory-{tag}-expected.json')
                    assert len(got)==len(want)==tr['passes']
                    for x,y in zip(got,want):
                        assert x['visits']==y['visits']
                        assert max(abs(u-v) for k in ['regretDelta','averageDelta','regret','average','profile'] for u,v in zip(x[k],y[k]))<1e-8
            for j,run in enumerate(r['runs']):
                check_run(poker,run,read(folder/'convergence'/(run['label']+'.json')))
                assert run['sampled']==(j>0) and run['seed']==(p['toySeeds'][j-1] if j else p['contractSeed'])
                point=run['points'][-1];assert point['gap']<=p['maxKuhnGap'] and abs(point['whiteValue']+1/18)<=p['maxKuhnValueError']
                max_kuhn=max(max_kuhn,point['gap'])
            for label in r['negativeControls']:
                assert read(folder/f'invalid-{label}/rejected.execution.json')['returncode']==2
                assert 'native_solver_error' in (folder/f'invalid-{label}/rejected.stderr').read_text()
        comparisons=[];overshoots=[];instrumented=[]
        for index,spec in enumerate(p['cases']):
            folder=out/f'case-{index}';row=read(folder/'result.json');raw=read(ROOT/spec['tree']);game=Game(raw,[1.]*len(raw['roots']))
            assert row['passed'] and row['perfectRecall'] and row['rootSizes']==game.root_sizes and row['nodes']==len(game.nodes)
            assert row['arithmetic']['passed'] and row['arithmetic']['maxError']<1e-9
            max_raw=max(max_raw,row['arithmetic']['maxError'])
            check_graph(game,folder/'native/graph.txt')
            assert row['peakRssKiB']<p['resources']['workerMemoryGiB']*1024**2
            modes=['work','time'] if index%2==0 else ['time','work']
            expected=[(mode,pair,s) for mode in modes for pair in range(4) for s in ([False,True] if (index+pair)%2==0 else [True,False])]
            assert len(row['runs'])==16
            for seq,(run,key) in enumerate(zip(row['runs'],expected)):
                assert (run['mode'],run['pair'],run['sampled'])==key and run['sequence']==seq
                assert run['seed']==spec['seeds'][key[1]] and not run['instrumented']
                check_run(game,run,read(folder/'native'/(run['label']+'.json')))
                targets=[len(game.nodes)*n for n in p['workPasses']] if key[0]=='work' else p['seconds']
                assert [pt['target'] for pt in run['points']]==targets
                if key[0]=='time':overshoots += [pt['solveSeconds']-pt['target'] for pt in run['points']]
            assert len(row['instrumented'])==2
            for j,run in enumerate(row['instrumented']):
                assert run['instrumented'] and run['sampled']==bool(j) and run['seed']==spec['instrumentSeed']
                assert run['points'][0]['target']==len(game.nodes)*p['instrumentPasses']
                check_run(game,run,read(folder/'native'/(run['label']+'.json')))
                instrumented.append(dict(index=index,sampled=run['sampled'],point={k:v for k,v in run['points'][0].items() if k!='profile'}))
            modes={}
            for mode in ['work','time']:
                pairs=[]
                for j in range(4):
                    group={r['sampled']:r['points'][-1] for r in row['runs'] if r['mode']==mode and r['pair']==j};d,s=group[False],group[True]
                    pairs.append(dict(pair=j,denseGap=d['gap'],sampledGap=s['gap'],gapRatio=s['gap']/max(d['gap'],1e-9),
                                      timeRatio=s['solveSeconds']/d['solveSeconds'],visitRatio=s['visits']/d['visits']))
                modes[mode]=dict(pairs=pairs,medianGapRatio=statistics.median(x['gapRatio'] for x in pairs),
                    denseMedianGap=statistics.median(x['denseGap'] for x in pairs),sampledMedianGap=statistics.median(x['sampledGap'] for x in pairs),
                    medianTimeRatio=statistics.median(x['timeRatio'] for x in pairs),medianVisitRatio=statistics.median(x['visitRatio'] for x in pairs))
            t=modes['time'];comparisons.append(dict(index=index,modes=modes,
                nonRegressionPassed=t['sampledMedianGap']<=p['nonRegressionFactor']*t['denseMedianGap']+p['nonRegressionSlack'],
                worstSeedPassed=all(x['sampledGap']<=p['worstSeedFactor']*x['denseGap']+p['worstSeedSlack'] for x in t['pairs'])))
        gate=read(out/'gate.json');assert gate['comparisons']==comparisons
        quality=sum(x['nonRegressionPassed'] for x in comparisons);ratio=statistics.median(x['modes']['time']['medianGapRatio'] for x in comparisons)
        tails=all(x['worstSeedPassed'] for x in comparisons);clocks=max(overshoots)<=p['maximumOvershootSeconds']
        passed=quality>=p['minimumQualityCases'] and ratio<=p['maximumMedianGapRatio'] and tails and clocks
        assert gate['usefulnessPassed']==passed and gate['medianEqualTimeGapRatio']==ratio and gate['qualityCases']==quality
        result=dict(artifactAuditPassed=True,studyCompleted=True,mechanicsPassed=True,usefulnessPassed=passed,
            sourcePins=len(p['hashes']),remotePins=len(before),unchangedBinaries=len(binaries),actualWorkers=8,
            comparisons=comparisons,qualityCases=quality,medianEqualTimeGapRatio=ratio,worstSeedsPassed=tails,
            clockMeasurementsPassed=clocks,maximumOvershoot=max(overshoots),maxRawError=max_raw,maxTrajectoryError=max_trajectory,
            maximumKuhnGap=max_kuhn,instrumented=instrumented,trainingRuns=154,
            strengthEvidence=False,defaultChanged=False,nativeFixedGameGain=passed)
    with a.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(result))


if __name__=='__main__':main()
