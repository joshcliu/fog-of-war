"""Independently solve each restricted game as an LP and grade the archived branch choices."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
from statistics import median
import random
import sys
from zipfile import ZipFile

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.rc1_king_risk.review import original_files
from benchmarks.submission_composition.study import read, save, sha
ID='sketch5-rc1-reply-challenge-2026-11-19-v1'
DEST=ROOT/'results/local-rc1-reply-challenge-review-2026-11-19-v1'


def value(rows, mix):
    """Own strategy is one probability simplex per view; each defender view can take its best reply."""
    base=0.
    reply_sizes={}
    own_sizes={}
    active=[]
    for r in rows:
        w=r['mass']*mix[r['arm']]
        if not w:continue
        if r['reply']<0:
            base+=w*r['static']
        else:
            g=r['reply']
            assert reply_sizes.setdefault(g,len(r['edges']))==len(r['edges'])
            active.append((r,w))
            for e in r['edges']:
                h=e['own']
                if h>=0: assert own_sizes.setdefault(h,len(e['values']))==len(e['values'])
    if not active:return base
    zcol={g:i for i,g in enumerate(reply_sizes)}
    offset=len(zcol);bounds=[(-1.,1.)]*offset
    c=[-1.]*offset
    own_col={}; er=[];ec=[]
    for n,(h,size) in enumerate(own_sizes.items()):
        own_col[h]=offset
        er.extend([n]*size);ec.extend(range(offset,offset+size))
        offset+=size;bounds.extend([(0.,1.)]*size);c.extend([0.]*size)
    row_ids={(g,b):j for j,(g,b) in enumerate((g,b) for g,n in reply_sizes.items() for b in range(n))}
    ir=[];ic=[];iv=[];rhs=np.zeros(len(row_ids))
    for (g,_),i in row_ids.items():
        ir.append(i);ic.append(zcol[g]);iv.append(1.)
    for r,w in active:
        for j,e in enumerate(r['edges']):
            i=row_ids[r['reply'],j]
            if e['own']<0:
                rhs[i]+=w*e['values'][0]
            else:
                start=own_col[e['own']]
                for k,v in enumerate(e['values']):
                    if v:
                        ir.append(i);ic.append(start+k);iv.append(-w*v)
    a=coo_matrix((iv,(ir,ic)),shape=(len(row_ids),offset)).tocsr()
    eq=coo_matrix((np.ones(len(ec)),(er,ec)),shape=(len(own_sizes),offset)).tocsr() if own_sizes else None
    sol=linprog(c,A_ub=a,b_ub=rhs,A_eq=eq,b_eq=np.ones(len(own_sizes)) if own_sizes else None,
                bounds=bounds,method='highs')
    if not sol.success:raise RuntimeError(sol.message)
    return base-sol.fun


def outcome(game,arm):
    file,=original_files(game,arm,'replay.json.gz')
    with gzip.open(file,'rt') as stream:g=json.load(stream)
    assert not g.get('failedSide') and g['reason'] not in ('Time forfeit','Bot exited','Bot stopped responding')
    assert g['result'] in ('1-0','0-1','1/2-1/2')
    points=.5 if g['result']=='1/2-1/2' else float((g['result']=='1-0')==game.endswith('-white'))
    return points,sha(file)


def panel(rows,rule):
    changed=[r for r in rows if r[rule]]
    diffs=defaultdict(list)
    for r in rows: diffs[r['family']].append((r['escapePoints']-r['originalPoints']) if r[rule] else 0.)
    groups=list(diffs.values())
    rng=random.Random(20871954)
    boot=[]
    for _ in range(10000):
        b=rng.choices(groups,k=len(groups));boot.append(sum(map(sum,b))/sum(map(len,b)))
    boot.sort()
    gain=sum(r['escapePoints']-r['originalPoints'] for r in changed)
    return dict(changed=len(changed),families=len({r['family'] for r in changed}),gain=gain,points=26.5+gain,
                better=sum(r['escapePoints']>r['originalPoints'] for r in changed),
                worse=sum(r['escapePoints']<r['originalPoints'] for r in changed),paired95=[boot[249],boot[9749]])


def main():
    p=read(ROOT/'benchmarks/plans'/(ID+'.json'));out=ROOT/p['output']
    assert read(out/'protocol.json')==p and all(sha(ROOT/f)==h for f,h in p['hashes'].items())
    assert sha(ROOT/p['package'])==p['remoteHashes'][p['package']]
    build=read(out/'build.json');assert build['probe']==sha(out/'probe') and build['cpp']==sha(ROOT/'benchmarks/rc1_reply_challenge/probe.cpp')
    with ZipFile(ROOT/p['package']) as archive:
        for f,digest in build['source'].items():
            path=out/'native'/f
            assert path.read_bytes()==archive.read('native/'+f) and sha(path)==digest
    completion=read(out/'summary.json');assert completion['closed']==completion['passed']==63 and completion['receipts']==sha(out/'receipts.jsonl')
    receipts=[json.loads(line) for line in (out/'receipts.jsonl').read_text().splitlines()]
    assert len(receipts)==len({r['id'] for r in receipts})==63 and all(r['ok'] for r in receipts)
    byid={r['id']:r for r in receipts}
    cert={r['game']:r for r in read(ROOT/'results/local-rc1-first-escape-exposures-2026-11-19.json')['cases']}
    examples={r['id']:r for r in read(ROOT/'results/local-submitted-v5-field-belief-2026-11-19-v1/review.json')['detail']}
    lanes=read(out/'allocation.json')['lanes']
    assert len(set(x for l in lanes for x in l))==sum(map(len,lanes))
    rows=[]
    for c in read(ROOT/p['packets']):
        d=out/'decisions'/c['id'];f=d/'decision.json';r=read(f)
        assert byid[c['id']]['sha256']==sha(f) and r['trees']==sha(d/'trees.jsonl') and c==read(d/'private.json')
        assert read(d/'worker/command.json')['cpuLane'] in lanes
        resource=read(d/'worker/execution.json');assert resource['returncode']==0 and resource['peakProcessTreeRssBytes']<=8*1024**3
        n,x=(cert[c['id']]['worlds'],cert[c['id']]['originalExposedWorlds']) if c['panel']=='paired' else (
            examples[c['id']]['arms'][0]['count'],examples[c['id']]['arms'][0]['actualRisk'])
        if c['panel']=='paired': assert r['safe']==cert[c['id']]['chosen'] and r['risk']==cert[c['id']]['original']
        trees=[json.loads(line) for line in (d/'trees.jsonl').read_text().splitlines()]
        assert len(trees)==len(r['replicates'])==2
        for t,rep in zip(trees,r['replicates']):
            assert t['worlds']==n and t['exposed']==x and [t['sampleSafe'],t['sampleExposed']]==[min(n-x,16),min(x,16)]
            for arm in (0,1):
                sub=[v for v in t['rows'] if v['arm']==arm]
                assert len(sub)==t['sampleSafe']+t['sampleExposed'] and abs(sum(v['mass'] for v in sub)-1)<1e-10
                if arm==0: assert abs(sum(v['mass'] for v in sub if v['reply']<0 and v['static']==-1.)-x/n)<1e-9
            fair=value(t['rows'],(.5,.5))
            assert abs(fair-sum(rep['arms'])/2)<=rep['gap']+2e-7
            rep['lpMixed']=fair;rep['lpPure']=[value(t['rows'],(1.,0.)),value(t['rows'],(0.,1.))]
            assert rep['favorEscape']==(rep['advantage']>.03+rep['gap'])
        reps=r['replicates']
        assert bool(r['switch'])==all(v['favorEscape'] for v in reps)
        rows.append(dict(id=c['id'],panel=c['panel'],original=c['turns'][-1]['move'],safe=c['safe'],
                  primary=r['switch'],replicates=reps,seconds=resource['elapsedSeconds'],
                  pure=all(v['lpPure'][1]-v['lpPure'][0]>.03 for v in reps),
                  static=all(v['static'][1]-v['static'][0]>.03 for v in reps),
                  one=all(v['oneReply'][1]-v['oneReply'][0]>.03 for v in reps)))
    # Score only after every sealed policy, certificate and independent solve is verified.
    held=[r for r in rows if r['panel']=='paired']
    for r in held:
        r['family']=int(r['id'].split('-')[1])
        for arm,prefix in [('risk','original'),('escape','escape')]:
            r[prefix+'Points'],r[prefix+'Replay']=outcome(r['id'],arm)
    assert sum(r['originalPoints'] for r in held)==26.5 and sum(r['escapePoints'] for r in held)==20
    score={key:panel(held,key) for key in ['primary','pure','static','one']}
    primary=score['primary']
    reports=[v for r in held for v in r['replicates']]
    fieldrows=[r for r in rows if r['panel']=='arena-example']
    report=dict(paired=len(held),families=len({r['family'] for r in held}),score=score,
                examples=len(fieldrows),exampleSwitches=sum(r['primary'] for r in fieldrows),cpuLanes=len(lanes),
                medianCalls=median(v['calls'] for v in reports),medianEngineSecondsPerReplicate=median(v['seconds'] for v in reports),
                medianGap=median(v['gap'] for v in reports),medianSharedReplyGroups=median(v['sharedAcrossRootMoves'] for v in reports),
                advance=primary['gain']>=3 and primary['families']>=10 and primary['paired95'][0]>0)
    DEST.mkdir(exist_ok=True);save(DEST/'cases.json',rows);save(DEST/'summary.json',report);print(json.dumps(report))


if __name__=='__main__':main()
