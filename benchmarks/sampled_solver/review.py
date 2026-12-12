"""Independent artifact/work accounting and saved-policy audit; no training."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.sampled_solver.finite import Game
from research.sampled_solver import kuhn


def read(p): return json.loads(p.read_text())
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True);a=ap.parse_args()
    p=read(a.plan);out=ROOT/p['output'];terminal=read(out/'terminal.json')
    assert read(out/'protocol.json')==p
    manifest=read(out/'manifest.json');before=read(out/'inputs-before.json')
    assert before==read(out/'inputs-after.json')==manifest['hashes']
    assert manifest['protocolSha256']==sha(a.plan)
    assert all(sha(ROOT/f)==h for f,h in p['hashes'].items())
    assert all(before[f]==h for f,h in p['hashes'].items())
    job=next(j for j in read(ROOT/'results/remote-status.json')['jobs'] if j['id']==p['id'])
    assert job['status'] in ('completed','failed') and not job['processPresent']
    hw=read(out/'hardware.json');lanes=hw['lanes']
    assert hw['actualWorkers']==len(lanes)==8
    assert len({c for lane in lanes for c in lane})==sum(map(len,lanes))
    attempts=[]
    for folder in sorted(out.iterdir()):
        f=folder/'execution.json'
        if folder.is_dir() and f.exists():
            e=read(f);assert e['cpus']==lanes[e['lane']]
            assert e['command'][0:2]==['taskset','-c']
            assert e['command'][2]==','.join(map(str,e['cpus']))
            attempts.append(dict(label=folder.name,**e))
    if terminal['failed']:
        result=dict(artifactAuditPassed=True,studyCompleted=False,terminal=terminal,
                    attempts=attempts,failure=read(out/'failure.json'),sourcePins=len(p['hashes']),
                    unchangedTerminalHashes=True,defaultChanged=False)
    else:
        assert len(attempts)==9 and all(x['returncode']==0 and not x['timedOut'] for x in attempts)
        contracts=read(out/'contracts/result.json');assert contracts['passed']
        game=Game(kuhn.tree())
        for run in contracts['runs']:
            gap=game.gap(run['profile']);v=game.value(run['profile']);point=run['points'][-1]
            assert abs(gap-point['gap'])<1e-10 and abs(v-point['whiteValue'])<1e-10
            assert gap<=p['maxKuhnGap'] and abs(v+1/18)<=p['maxKuhnValueError']
        comparisons=[]
        for i,spec in enumerate(p['cases']):
            folder=out/f'case-{i}';row=read(folder/'result.json');assert row['passed']
            raw=read(ROOT/spec['tree']);game=Game(raw,[1.]*len(raw['roots']))
            assert row['nodes']==len(game.nodes) and row['rootSizes']==game.root_sizes
            assert row['peakRssKiB']<p['resources']['workerMemoryGiB']*1024**2
            assert row['arithmetic']['passed'] and row['arithmetic']['maxError']<1e-9
            assert len(row['runs'])==5
            for j,run in enumerate(row['runs']):
                profile=read(folder/f'profile-{j}.json');assert set(profile)==set(game.infos)
                for info,(_,keys) in game.infos.items():
                    probs=profile[info];assert len(probs)==len(keys)
                    assert all(math.isfinite(v) and v>=0 for v in probs)
                    assert abs(sum(probs)-1.)<1e-10
                point=run['points'][-1]
                assert abs(game.gap(profile)-point['gap'])<1e-10
                assert abs(game.value(profile)-point['whiteValue'])<1e-10
                assert run['sampled']==(j>0) and run['seed']==spec['seeds'][max(0,j-1)]
                for n,pt in zip(p['passes'],run['points']):
                    assert pt['workTarget']==len(game.nodes)*n
                    assert pt['workTarget']<=pt['visits']<pt['workTarget']+max(game.root_sizes if j else [len(game.nodes)])
                    assert pt['solveSeconds']>0 and pt['auditSeconds']>=0
                    if not j:assert pt['iterations']==n
            dense=row['runs'][0]['points'][-1];sampled=[r['points'][-1] for r in row['runs'][1:]]
            gap=statistics.median(r['gap'] for r in sampled)
            ratio=statistics.median(r['solveSeconds'] for r in sampled)/dense['solveSeconds']
            comparisons.append(dict(index=i,denseGap=dense['gap'],sampledMedianGap=gap,
                sampledMaximumGap=max(r['gap'] for r in sampled),timeRatio=ratio,
                qualityPassed=gap<=dense['gap']+p['qualityTolerance']))
        gate=read(out/'gate.json');assert gate['comparisons']==comparisons
        quality=sum(r['qualityPassed'] for r in comparisons);ratio=statistics.median(r['timeRatio'] for r in comparisons)
        passed=quality>=p['minimumQualityCases'] and ratio<=p['maximumMedianTimeRatio']
        assert gate['usefulnessPassed']==passed
        result=dict(artifactAuditPassed=True,studyCompleted=True,mechanicsPassed=True,
            usefulnessPassed=passed,sourcePins=len(p['hashes']),remotePins=len(before),
            unchangedTerminalHashes=True,comparisons=comparisons,qualityCases=quality,
            medianTimeRatio=ratio,kuhnMaximumGap=max(r['points'][-1]['gap'] for r in contracts['runs']),
            actualWorkers=8,defaultChanged=False,strengthEvidence=False,nativeSpeedupEstablished=False)
    with a.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(result))


if __name__=='__main__':main()
