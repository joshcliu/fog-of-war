"""Independent passive review of the fetched, completed monotonic-guard cohort."""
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


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True);a=ap.parse_args()
    plan=read(a.plan);out=ROOT/plan['output']
    assert read(out/'protocol.json')==plan and not read(out/'terminal.json')['failed']
    before=read(out/'inputs-before.json');assert before==read(out/'inputs-after.json')
    frozen=read(out/'frozen-manifest.json');assert frozen['hashes']==before and frozen['protocolSha256']==sha(a.plan)
    for name,h in {**plan['hashes'],**plan['remoteHashes']}.items():assert sha(ROOT/name)==h,name
    contracts=read(out/'contracts/result.json');assert contracts['passed'] and contracts['negativeControls']==8
    assert len(contracts['edges'])==3
    for fixture in contracts['edges']:
        assert fixture['arms']['parent']==fixture['arms']['off']
        assert fixture['arms']['on']['move']==fixture['arms']['parent']['move']
    qualification=read(out/'qualification.json')
    assert qualification['passed'] and qualification['cases']==4 and qualification['diagnosticMaterialGuardsBypassed']
    from benchmarks.public_prior.features import prefix
    for i,case in enumerate(plan['cases']):
        expected=prefix(read(ROOT/case['replay']),case['side'],case['ply'])
        runs={arm:read(out/f'qualification-{i}-{arm}/result.json')for arm in ('parent','off','on')}
        assert runs['parent']['fixed']==runs['off']['fixed']
        assert runs['parent']['fixed']['raw']==runs['on']['fixed']['raw']
        for arm,r in runs.items():
            assert r['passed'] and r['diagnosticMaterialGuardsBypassed']
            assert read(out/f'qualification-{i}-{arm}/private.json')==expected
            assert not r['row']['guards'] and not r['row']['error']
            assert r['fixed']['move']in expected['features']['legal']
            assert r['row']['iterations']==plan['qualificationIterations']
            assert r['row']['decisionSeconds']<=r['row']['budgetSeconds']+.15
            assert read(out/f'qualification-{i}-{arm}/execution.json')['returncode']==0
    from benchmarks.guard_monotonic_games.audit import audit
    from benchmarks.continual_search.startup_admission import audit as startup_audit
    startup=startup_audit(sorted(out.glob('*/game/startup-admission.jsonl')),2)
    assert startup==read(out/'startup-admission-audit.json') and startup['initializations']==64
    startup_qualification=startup_audit(sorted(out.glob('qualification-*/startup.jsonl')),2)
    assert startup_qualification['initializations']==12
    games=[];evidence={};aggregates={}
    for stage in ('safety','screen'):
        assert read(out/(stage+'-complete.json'))['passed']
        active=0
        for spec in plan[stage]:
            folder=out/spec['id']/'game'
            replay=read(folder/'replay.json');summary=read(folder/'summary.json')
            assert read(folder/'spec.json')==spec
            ex=read(folder.parent/'execution.json');assert ex['returncode']==0 and ex['peakProcessTreeRssBytes']<8*1024**3
            metrics={}
            for side in (True,False):
                name='candidate'if side==spec['white']else'opponent'
                path=folder/(name+'-metrics.jsonl')
                metrics['white'if side else'black']=[json.loads(s)for s in path.read_text().splitlines()]
                evidence[str(path.relative_to(ROOT))]=sha(path)
            identity=json.loads((folder/'candidate-metrics.startup.jsonl').read_text().splitlines()[0])
            assert identity['nativeSha256']==plan['qualifiedNativeSha256'] and identity['mode']=='on'
            assert identity['patchSha256']==plan['hashes']['benchmarks/guard_monotonic/patch.py']
            result=audit(replay,metrics,spec,{**plan,**plan['timeControls'][stage]})
            stored=read(folder/'audit.json')
            for k,v in result.items():assert stored[k]==v
            assert stored['turnIsolation'] and stored['maximumBotRssBytes']<8*1024**3
            for event in read(folder/'isolation.json'):
                if event['operation']=='freeze':assert all('T'in p['state']or'Z'in p['state']for p in event['processes'])
            score=.5 if replay['result']=='1/2-1/2'else float(replay['result']==('1-0'if spec['white']else'0-1'))
            assert summary==dict(**spec,stage=stage,score=score,result=replay['result'],reason=replay['reason'],
                failure=None,plies=len(replay['frames'])-1,seconds=summary['seconds'])
            games.append(summary);evidence[str((folder/'replay.json').relative_to(ROOT))]=sha(folder/'replay.json')
            color='white'if spec['white']else'black';active+=result['decisionAudit'][color]['completedPrunes']>0
            for actor,actor_color in [('candidate',color),('opponent','black'if spec['white']else'white')]:
                key=stage+'-'+actor;total=aggregates.setdefault(key,Counter())
                info=result['decisionAudit'][actor_color]
                for field in ('decisions','emptyBeliefDecisions','completedPrunes','changedPrunes','incompleteGuards'):total[field]+=info[field]
        if stage=='safety':assert active>=4
    progress=read(out/'progress.json')
    assert progress['status']=='completed'and len(progress['attempts'])==32 and all(r['ok']for r in progress['attempts'])
    assert sorted(progress['games'],key=lambda g:g['id'])==sorted(games,key=lambda g:g['id'])
    screen=[g for g in games if g['stage']=='screen'];pairs={}
    for g in screen:pairs.setdefault(g['seed'],[]).append(g['score'])
    assert len(screen)==24 and sum(g['white']for g in screen)==12 and len(pairs)==12
    assert all(len(v)==2 for v in pairs.values())
    points=sum(g['score']for g in screen)
    result=dict(games=24,points=points,wins=sum(g['score']==1 for g in screen),draws=sum(g['score']==.5 for g in screen),
        losses=sum(g['score']==0 for g in screen),advanced=points>=15,forfeits=0)
    gate=read(out/'gate.json');assert result==gate['results']['fogitos-v5']and gate['advanced']==result['advanced']
    values=[sum(v)/2 for v in pairs.values()];rng=random.Random(95799991)
    boot=sorted(sum(rng.choices(values,k=12))/12 for _ in range(10000))
    review=dict(passed=True,sourcePins=len(plan['hashes']),runtimePins=len(before),games=32,
        safetyPoints=sum(g['score']for g in games if g['stage']=='safety'),screen=result,
        pairedBootstrap95=[boot[249],boot[9749]],aggregates=aggregates,defaultChanged=False,
        arenaUpload=False,topFiveEstablished=False,evidenceHashes=evidence)
    with a.output.open('x')as stream:json.dump(review,stream,indent=2);stream.write('\n')
    print(json.dumps({k:v for k,v in review.items()if k!='evidenceHashes'},indent=2))


if __name__=='__main__':main()
