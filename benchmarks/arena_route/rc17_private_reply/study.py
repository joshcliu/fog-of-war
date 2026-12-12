"""Immutable, conditional RC17 strength study using the qualified match harness."""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from build import build, sha
from estimate import summarize

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent.parent
P=json.loads((HERE/'protocol.json').read_text())


def main():
    with (HERE/'started.json').open('x') as f:
        json.dump(dict(pid=os.getpid(),time=time.time()),f)
    if HERE.name!=P['id'] or any(k.startswith('FOW_') for k in os.environ):
        raise ValueError('Invalid experiment context')
    subprocess.run(['sha256sum','--quiet','-c','sources.sha256'],cwd=HERE,check=True)
    for path,digest in P['dependencySHA256'].items():
        if sha(ROOT/path)!=digest:
            raise ValueError(('Changed harness dependency',path))
    sys.path.insert(0,str(HERE.parent/'rc12c-overnight-belief-20261201-v1'))
    import overnight as legacy
    host=legacy.host
    write=host.write
    host.HERE=HERE
    host.PLAN={**P,'panels':{f'{s}-{op}':v for s in ('screen','confirmation','transfer') for op,v in P[s].items()}}
    write(HERE/'progress.json',dict(stage='validating inputs and seed blocks'))
    for name,digest in host.HARNESS.items():
        if sha(ROOT/'src'/name)!=digest:raise ValueError(('Changed harness',name))
    for name,digest in {P['base']:P['baseSHA256'],**P['opponentHashes']}.items():
        host.verify(ROOT/'release'/name,digest)
    host.check_seeds()
    write(HERE/'progress.json',dict(stage='building and qualifying RC17'))
    candidate,digest=build(HERE,ROOT,P,host,legacy.available)
    packages={'candidate':candidate,'stock':ROOT/'release'/P['base'],'v10control':ROOT/'release/v10-rc19'}
    base_launch=host.launch
    host.PLAN=P
    host.acquire=legacy.available
    host.seeds=lambda spec,pair,color:(spec['firstSeed']+pair,spec['firstSeed']+pair+P['opponentSeedOffset'])
    def launch(slot,stage,item,specs):
        host.PACKAGE=packages[item[1]]
        return base_launch(slot,stage,item,specs)
    def validate(stage,item,specs,lane):
        legacy.BASE=packages[item[1]]
        legacy.P=P
        row=legacy.validate(stage,item,specs,lane)
        if min(row['candidateClock'],row['opponentClock'])<=0:
            raise ValueError(('Nonpositive final clock',item))
        op,arm,pair,color=item
        log=host.HERE/stage/op/'metrics'/f'{arm}-{pair:03d}-{color}.candidate.jsonl'
        metrics=[json.loads(s) for s in log.read_text().splitlines()]
        row['modelActiveTurns']=sum(r.get('privateReplySets',0)>0 for r in metrics)
        if arm!='candidate' and row['modelActiveTurns']:
            raise ValueError('Contaminated control')
        return row
    host.launch,host.validate=launch,validate
    results={}
    for name in ('safety','screen','confirmation','transfer'):
        spec=P[name]
        host.HERE=legacy.HERE=HERE/name
        write(HERE/'progress.json',dict(stage=name,ledger=f'{name}/progress.json'))
        for op in spec:
            directory=host.HERE/'runners'/op
            directory.mkdir(parents=True)
            src=(ROOT/'src/runner.py').read_text()
            if src.count("else 'v7'")!=2:raise ValueError('Unknown runner')
            (directory/'runner.py').write_text(src.replace("else 'v7'",'else '+repr(op)))
            shutil.copy2(ROOT/'src/referee.py',directory/'referee.py')
        leases=[]
        try:
            rows=host.play('safety' if name=='safety' else 'field',spec,leases)
        finally:
            for _,handles in leases:
                for handle in handles: handle.close()
        host.verify(candidate,digest)
        result={op:summarize([r for r in rows if r['panel']==op],s) for op,s in spec.items()}
        results[name]=result
        write(host.HERE/'decision.json',result)
        if name=='safety':
            for c in ('white','black'):
                if not any(r['modelActiveTurns'] for r in rows if r['arm']=='candidate' and r['color']==c):
                    raise ValueError('No active search telemetry on seat '+c)
        elif name in ('screen','confirmation'):
            panel=result['v10-rc19'];rate=panel['scores']['candidate']
            if name=='screen':
                advance=rate['points']>=110 and panel['gain']['mean']>=.03
            else:
                advance=rate['mean']>.60 and rate['ci95'][0]>.50 and panel['gain']['mean']>0
            if not advance:
                break
    write(HERE/'decision.json',dict(results=results,lastStage=name,package=digest,
        lowerBoundAbove60=(results.get('confirmation',{}).get('v10-rc19',{}).get('scores',{})
                            .get('candidate',{}).get('ci95',[0])[0]>.60)))
    write(HERE/'progress.json',dict(stage='complete',lastStage=name))


if __name__=='__main__':
    try:
        main()
    except Exception as exc:
        with (HERE/'error.json').open('x') as f:json.dump(dict(error=repr(exc)),f)
        raise
