"""Passive independent review of the complete fetched game study."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def interval(values):
    rng=random.Random(95499991)
    scores=sorted(sum(rng.choices(values,k=len(values)))/len(values) for _ in range(10000))
    return [scores[249],scores[9749]]


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True);a=ap.parse_args()
    plan=read(a.plan);out=ROOT/plan['output'];terminal=read(out/'terminal.json')
    assert not terminal['failed'] and read(out/'protocol.json')==plan
    before=read(out/'inputs-before.json');assert before==read(out/'inputs-after.json')
    assert read(out/'frozen-manifest.json')['hashes']==before
    assert read(out/'frozen-manifest.json')['protocolSha256']==sha(a.plan)
    for name,h in plan['hashes'].items():assert sha(ROOT/name)==h,name
    for name,h in plan['remoteHashes'].items():assert sha(ROOT/name)==h,name
    contracts=read(out/'contracts/result.json')
    assert contracts['passed'] and contracts['negativeControls']==8 and contracts['wireReplayRounding']
    from benchmarks.public_prior_games.audit import audit
    summaries=[];decisions=0;sources=Counter();active=0;empty=0;maximum_pre=0.;maximum_gap=0.
    hashes={}
    for stage in ('safety','screen'):
        assert read(out/(stage+'-complete.json'))['passed']
        for spec in plan[stage]:
            folder=out/spec['id']/'game';replay=read(folder/'replay.json')
            summary=read(folder/'summary.json');assert read(folder/'spec.json')==spec
            execution=read(folder.parent/'execution.json')
            assert execution['returncode']==0 and execution['peakProcessTreeRssBytes']<8*1024**3
            metrics={}
            for side in (True,False):
                name='candidate' if side==spec['white'] else 'opponent';path=folder/(name+'-metrics.jsonl')
                metrics['white' if side else 'black']=[json.loads(s) for s in path.read_text().splitlines()]
                hashes[str(path.relative_to(ROOT))]=sha(path)
                if name=='candidate' or spec['opponent']=='uniform':
                    identity=json.loads(path.with_suffix('.startup.jsonl').read_text().splitlines()[0])
                    assert identity['nativeSha256']==plan['qualifiedNativeSha256'] and identity['modelSha256']==plan['modelSha256']
            result=audit(replay,metrics,spec,{**plan,**plan['timeControls'][stage]})
            stored=read(folder/'audit.json')
            for key,value in result.items():assert stored[key]==value
            assert stored['turnIsolation'] and stored['maximumBotRssBytes']<8*1024**3
            for event in read(folder/'isolation.json'):
                if event['operation']=='freeze':
                    assert all('T' in p['state'] or 'Z' in p['state'] for p in event['processes'])
            score=.5 if replay['result']=='1/2-1/2' else float(replay['result']==('1-0' if spec['white'] else '0-1'))
            assert summary==dict(**spec,stage=stage,score=score,result=replay['result'],reason=replay['reason'],
                failure=None,plies=len(replay['frames'])-1,seconds=summary['seconds'])
            summaries.append(summary);hashes[str((folder/'replay.json').relative_to(ROOT))]=sha(folder/'replay.json')
            color='white' if spec['white'] else 'black';r=result['decisionAudit'][color]
            decisions+=r['decisions'];sources.update(r['sources']);active+=r['activePriorDecisions'];empty+=r['emptyBeliefDecisions']
            maximum_pre=max(maximum_pre,r['maxPreludeSeconds']);maximum_gap=max(maximum_gap,r['maxTransportGapSeconds'])
    progress=read(out/'progress.json');assert progress['status']=='completed' and len(progress['attempts'])==56
    assert all(r['ok'] for r in progress['attempts'])
    assert sorted(progress['games'],key=lambda g:g['id'])==sorted(summaries,key=lambda g:g['id'])
    from benchmarks.continual_search.startup_admission import audit as audit_startup
    startup=audit_startup(sorted(out.glob('*/game/startup-admission.jsonl')),2)
    assert startup==read(out/'startup-admission-audit.json') and startup['initializations']==112
    gate=read(out/'gate.json');results={}
    for opponent in ('uniform','fogitos-v5'):
        games=[g for g in summaries if g['stage']=='screen' and g['opponent']==opponent]
        assert len(games)==24 and sum(g['white'] for g in games)==12
        pairs={}
        for g in games:pairs.setdefault(g['seed'],[]).append(g['score'])
        assert len(pairs)==12 and all(len(v)==2 for v in pairs.values())
        points=sum(g['score'] for g in games)
        result=dict(games=24,points=points,wins=sum(g['score']==1 for g in games),
            draws=sum(g['score']==.5 for g in games),losses=sum(g['score']==0 for g in games),
            advanced=points>=15,forfeits=0)
        assert result==gate['results'][opponent]
        results[opponent]=dict(**result,pairedBootstrap95=interval([sum(v)/2 for v in pairs.values()]))
    assert gate['advanced']==all(r['advanced'] for r in results.values())
    result=dict(passed=True,completed=True,sourcePins=len(plan['hashes']),runtimePins=len(before),
        games=56,results=results,advanced=gate['advanced'],candidateDecisions=decisions,sources=dict(sources),
        activePriorDecisions=active,emptyBeliefDecisions=empty,maxPreludeSeconds=maximum_pre,
        maxTransportGapSeconds=maximum_gap,replayAndTelemetryHashes=hashes,
        defaultChanged=False,arenaUpload=False)
    with a.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k!='replayAndTelemetryHashes'},indent=2))


if __name__=='__main__':main()
