"""Independent closed-artifact arithmetic, privacy, clock and process audit."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'vendor/mit-starter'),str(ROOT)]
from referee import FowBoard,fow_moves,observation


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def check_phase(row,feature):
    a=row['publishedAnalysis'];side=feature['side']=='white'
    assert row['policy']==a['policy'] and row['value']==a['value']
    assert a['selected']==min(a['policy'],key=lambda m:(-a['policy'][m],m))
    assert math.isclose(math.fsum(a['policy'].values()),1.,abs_tol=1e-12)
    assert all(math.isfinite(p) and p>=0 for p in a['policy'].values())
    roots={r['root']:r for r in a['roots']};mass=math.fsum(r['weight'] for r in roots.values())
    assert len(roots)==len(a['roots'])==row['currentRoots']
    assert math.isclose(mass,a['rootMass'],abs_tol=1e-12) and mass>0
    for root in roots.values():
        b=FowBoard(root['fen']);assert observation(b,side)==feature['observations'][-1]
        assert set(a['policy'])=={m.uci() for m in fow_moves(b)}
        assert math.isfinite(root['weight']) and root['weight']>=0
    for g in a['groups']:
        e=a['pMax']*g['alpha']*g['follow']+(1-a['pMax'])*g['maxmargin']
        assert math.isclose(e,g['entry'],abs_tol=1e-12)
        for r,q in zip(g['roots'],g['chance']):
            if r in roots:assert math.isclose(roots[r]['weight'],q*e,abs_tol=1e-12)
    for move,v in a['actionValues'].items():
        expected=math.fsum(r['weight']*r['actionValues'][move] for r in roots.values())/mass
        assert math.isclose(v,expected,abs_tol=1e-12)
        assert math.isfinite(v) and -1.-1e-12<=v<=1.+1e-12
    assert math.isclose(a['value'],math.fsum(p*a['actionValues'][m] for m,p in a['policy'].items()),abs_tol=1e-12)
    assert a['iteration']<=row['iterations'] and row['nodes']<=32768


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);ap.add_argument('--output',type=Path,required=True)
    args=ap.parse_args();p=read(args.plan);out=ROOT/p['output'];before=read(out/'inputs-before.json')
    assert before==read(out/'inputs-after.json')
    assert read(out/'protocol.json')==p
    assert read(out/'frozen-manifest.json')['protocolSha256']==sha(args.plan)
    assert all(sha(ROOT/f)==h and before[f]==h for f,h in p['hashes'].items())
    terminal=read(out/'terminal.json');rows=[];failures=[];processes=[]
    hw=read(out/'hardware.json');lanes=hw['lanes'];lane_limit=len(lanes)<=p['resources']['maximumWorkers']
    assert len({c for lane in lanes for c in lane})==4*len(lanes)
    for f in sorted(out.glob('*/execution.json')):
        e=read(f);command=read(f.parent/'command.json');assert command['cpuLane'] in lanes
        assert e['peakProcessTreeRssBytes']<p['resources']['rssGateGiB']*1024**3
        assert e['elapsedSeconds']<p['childSeconds'];processes.append(dict(name=f.parent.name,**e))
    for i,c in enumerate(p['cases']):
        folder=out/f'clocked-{i}';feature=read(ROOT/c['path'])
        if (folder/'failure.json').exists():failures.append(dict(case=c['id'],**read(folder/'failure.json')))
        for arm in c['order']:
            path=folder/(arm+'-decision.json')
            if not path.exists():continue
            d=read(path)
            assert d['ply']==feature['ply'] and d['directed']==(arm=='directed')
            assert d['source']!='emergency' and d['uci']['restarts']==d['uci']['hardKills']==0
            expected=min(max(0.,c['clock']-min(.25,.1*c['clock'])),min(5.,1.6+max(0.,c['clock']-10)/50))
            assert math.isclose(d['budgetSeconds'],expected,abs_tol=1e-12)
            assert d['seconds']<=expected+p['maxOvershootSeconds']
            check_phase(d['initialSearch'],feature)
            if d['refinedSearch']:check_phase(d['refinedSearch'],feature)
            assert d['search']==(d['refinedSearch'] or d['initialSearch'])
            assert d['move']==d['search']['publishedAnalysis']['selected']
            prior=read(folder/(arm+'-prelude.json'))
            assert prior['snapshot']['endpoint']==prior['endpoint'] and prior['snapshot']['digest']==prior['digest']
            assert prior['snapshot']['size']==prior['size']
            rows.append(dict(case=c['id'],arm=arm,move=d['move'],seconds=d['seconds'],budget=expected,
                refined=bool(d['refinedSearch']),added=len(d['addedFens']),worlds=d['currentWorlds'],
                priorFinished=prior['finished'],priorSize=prior['size'],beliefSeconds=d['beliefSeconds']))
    refined=sum(r['refined'] for r in rows);augmented=sum(r['added']>0 for r in rows)
    qualifies=not terminal['failed'] and lane_limit and not failures and len(rows)==16 and refined>=12 and augmented>=1 and all(e['returncode']==0 for e in processes)
    if (out/'gate.json').exists():
        g=read(out/'gate.json');assert g['passed']==qualifies and g['refinedDecisions']==refined and g['augmentedDecisions']==augmented
    result=dict(artifactConsistencyPassed=True,studyGatePassed=qualifies,localPins=len(p['hashes']),remotePins=len(before),
        decisions=rows,failures=failures,processes=processes,actualLanes=len(lanes),declaredMaximumLanes=p['resources']['maximumWorkers'],
        resourceLimitMet=lane_limit,refinedDecisions=refined,augmentedDecisions=augmented,
        privateRootsChecked=True,weightedValuesChecked=True,clockedWorkIncludesLatestTransition=True,
        priorHistoryPreparedOffClock=True,strengthEvidence=False)
    with args.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('decisions','processes')},indent=2))


if __name__=='__main__':main()
