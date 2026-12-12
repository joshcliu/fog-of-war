"""Run both submitted-format packages on fresh paired seeds, with per-seat receipts."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from estimate import analyze
from package import build

HERE=Path(__file__).resolve().parent
RUNS=HERE.parent
ROOT=RUNS.parent
P=json.loads((HERE/'protocol.json').read_text())
STOCK=ROOT/'release'/P['base']
CANDIDATE=HERE/P['checkpoint']
for name,digest in P['dependencySHA256'].items():
    if hashlib.sha256((RUNS/name).read_bytes()).hexdigest()!=digest:
        raise RuntimeError('Changed dependency '+name)
prior=RUNS/'rc12c-overnight-belief-20261201-v1'
sys.path.insert(0,str(prior))
import overnight as legacy

host=legacy.host
launch_game=host.launch


def launch(slot,stage,item,specs):
    host.PACKAGE=CANDIDATE if item[1]=='white' else STOCK
    return launch_game(slot,stage,item,specs)


def validate(stage,item,specs,lane):
    op,arm,pair,color=item
    package=CANDIDATE if arm=='white' else STOCK
    overrides=P['whiteOverrides'] if arm=='white' and color=='white' else {}
    legacy.BASE=package
    legacy.P={**P,'arms':{**P['arms'],arm:overrides}}
    row=legacy.validate(stage,item,specs,lane)
    gamefile=HERE/stage/op/'games'/f'{arm}-{pair:03d}-{color}.json.gz'
    if package==CANDIDATE:
        with gzip.open(gamefile,'rt') as f:
            receipt=json.loads(json.load(f)['privateDiagnostics'][color].splitlines()[0])
        if receipt['side']!=color[0]: raise ValueError(('Private seat disagreement',item))
    row['actualOverrides']=overrides
    return row


def main():
    with (HERE/'started.json').open('x') as f:
        json.dump(dict(pid=os.getpid(),time=time.time()),f)
    if HERE.name!=P['id'] or any(k.startswith('FOW_') for k in os.environ):
        raise RuntimeError('Unexpected run context')
    host.write(HERE/'progress.json',dict(stage='checking seed blocks and package'))
    subprocess.run(['sha256sum','--quiet','-c','sources.sha256'],cwd=HERE,check=True)
    host.HERE=legacy.HERE=HERE
    host.PLAN=legacy.P=P
    host.acquire=legacy.available
    host.schedule=legacy.schedule
    host.seeds=lambda spec,pair,color:(spec['firstSeed']+pair,spec['firstSeed']+pair+P['opponentSeedOffset'])
    host.check_seeds()
    host.verify(STOCK,P['parentSHA256'])
    for op,digest in P['opponentHashes'].items():host.verify(ROOT/'release'/op,digest)
    built=build(STOCK,CANDIDATE,P)
    host.verify(CANDIDATE,built['sha256'])
    for name,digest in host.HARNESS.items():
        if host.digest(ROOT/'src'/name)!=digest:raise ValueError(('Changed match harness',name))
    for op in P['opponentHashes']:
        r=HERE/'runners'/op
        r.mkdir(parents=True)
        template=(ROOT/'src/runner.py').read_text()
        if template.count("else 'v7'")!=2:raise ValueError('Unrecognized runner')
        (r/'runner.py').write_text(template.replace("else 'v7'",'else '+repr(op)))
        shutil.copy2(ROOT/'src/referee.py',r/'referee.py')
    host.write(HERE/'preflight.json',dict(package=built,normalGames=len(host.schedule(P['panels'])),
        safetyGames=len(host.schedule(P['safety'])),fresh=True,base=P['parentSHA256'],opponents=P['opponentHashes']))
    host.validate=validate
    host.launch=launch
    leases=[]
    try:
        safety=host.play('safety',P['safety'],leases)
        host.write(HERE/'safety.json',{a:host.tally([r for r in safety if r['arm']==a]) for a in P['arms']})
        rows=host.play('field',P['panels'],leases)
    finally:
        for _,handles in leases:
            for handle in handles:handle.close()
    host.verify(CANDIDATE,built['sha256'])
    decision=analyze(rows,P['panels']['v10-rc19'])
    host.write(HERE/'decision.json',decision)
    host.write(HERE/'progress.json',dict(stage='complete',games=len(rows),whiteReplicated=decision['whiteReplicated'],
                                        beatsV10=decision['beatsV10']))


if __name__=='__main__':
    try:main()
    except Exception as exc:
        host.write(HERE/'error.json',dict(error=repr(exc)))
        raise

