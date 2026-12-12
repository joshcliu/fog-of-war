"""Run the archived referee harness on the actual two packages and check both seat receipts."""
import gzip
import json
from pathlib import Path
import random
import shutil
import statistics
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent.parent
PRE=HERE.parent/'rc13-clock-validation-20261130-v1'
sys.path.insert(0,str(PRE))
import run as host
sys.path.insert(0,str(PRE/'capacity'))
from capacity import available

P=json.loads((HERE/'protocol.json').read_text())
BUILD=HERE.with_name(HERE.name+'-build')
PACKAGES={'review':BUILD/'v11-rc15','base':ROOT/'release/v11-rc12c'}
LAUNCH=host.launch


def prepare(stage,spec):
    directory=HERE/stage
    directory.mkdir()
    host.HERE=directory
    host.PLAN={**P,'arms':{'base':{},'review':{}}}
    host.acquire=available
    host.seeds=lambda s,p,c:(s['firstSeed']+p,s['firstSeed']+p+P['opponentSeedOffset'])
    for n,digest in host.HARNESS.items():
        if host.digest(ROOT/'src'/n)!=digest:raise ValueError(('Changed harness',n))
    for op in spec:
        r=directory/'runners'/op
        r.mkdir(parents=True)
        src=(ROOT/'src/runner.py').read_text()
        if src.count("else 'v7'")!=2:raise ValueError('Unknown runner')
        (r/'runner.py').write_text(src.replace("else 'v7'","else "+repr(op)))
        shutil.copy2(ROOT/'src/referee.py',r/'referee.py')

    def launch(slot,phase,item,specs):
        host.PACKAGE=PACKAGES[item[1]]
        return LAUNCH(slot,phase,item,specs)
    host.launch=launch
    host.validate=validate


def validate(phase,item,specs,lane):
    op,arm,pair,c=item
    out=host.HERE/phase/op
    stem=f'{arm}-{pair:03d}-{c}'
    replay=out/'games'/(stem+'.json.gz')
    row=json.loads((out/'games'/(stem+'.row.json')).read_text())
    game=json.loads(gzip.decompress(replay.read_bytes()))
    other='white' if c=='black' else 'black'
    s,o=host.seeds(specs[op],pair,c)
    base,inc=(45,1) if phase=='safety' else (180,2)
    pts={'1-0':float(c=='white'),'0-1':float(c=='black'),'1/2-1/2':.5}[game['result']]
    if (row['infra'] or row['failedSide'] is not None or game.get('failedSide') is not None or game['reason'] not in host.ENDINGS
        or (row['arm'],row['pair'],row['color'],row['candidateSeed'],row['opponentSeed'],row['cpus'])!=(arm,pair,c,s,o,','.join(map(str,lane)))
        or (game[c],game[other],game['reason'],game['result'],pts)!=(arm,op,row['reason'],row['result'],row['points'])
        or game['timeControl']!={'baseSeconds':base,'incrementSeconds':inc}):
        raise ValueError(('Failed slot or referee receipt',item,row))
    for color,pkg,sd in ((c,PACKAGES[arm],s),(other,ROOT/'release'/op,o)):
        head=json.loads(game['privateDiagnostics'][color].splitlines()[0])
        if (head['checkpoint'],head['settings'],head['seed'])!=('fogitos-'+pkg.name,host.defaults(pkg),sd):
            raise ValueError(('Wrong package, flags or seed',item,color))
    digest=host.turn_costs(out,row)[1] if phase=='field' else host.digest(replay)
    return dict(**row,panel=op,replaySHA256=digest)


def grade(rows,spec):
    rng=random.Random(394001)
    reports={}
    weighted=[0.]*20000
    for op,s in spec.items():
        rr=[r for r in rows if r['panel']==op]
        means={}
        for a in ('review','base'):
            by_key={(r['pair'],r['color']):r['points'] for r in rr if r['arm']==a}
            means[a]=[(by_key[i,'white']+by_key[i,'black'])/2 for i in range(s['pairs'])]
        delta=[x-y for x,y in zip(means['review'],means['base'])]
        draws=[statistics.fmean(rng.choices(delta,k=len(delta))) for _ in weighted]
        weight={'v10-rc19':.5,'v9-rc3':.25,'v8-rc2':.25}[op]
        weighted=[x+weight*y for x,y in zip(weighted,draws)]
        score=sorted(statistics.fmean(rng.choices(means['review'],k=len(delta))) for _ in weighted)
        draws.sort()
        reports[op]=dict(arms={a:host.tally([r for r in rr if r['arm']==a]) for a in means},
                         reviewPoints95=[score[500],score[19499]],delta95=[draws[500],draws[19499]],delta=statistics.fmean(delta))
    weighted.sort()
    return dict(panels=reports,weightedDelta95=[weighted[500],weighted[19499]],minBank=min(r['candidateClock'] for r in rows))


def run(stage,spec):
    prepare(stage,spec)
    leases=[]
    try:rows=host.play('safety' if stage=='safety' else 'field',spec,leases)
    finally:
        for _,handles in leases:
            for handle in handles: handle.close()
    graded=grade(rows,spec)
    host.write(HERE/stage/'decision.json',graded)
    return graded
