"""Independently grade private one-turn forecasts against the official MIT referee."""
from collections import defaultdict
import json
from pathlib import Path
import random
import sys
from zipfile import ZipFile
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import referee
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.submission_composition.study import read,save,sha

ID='sketch5-submitted-v5-field-hazard-2026-11-19-v1'
DEST=ROOT/'results/local-submitted-v5-field-hazard-review-2026-11-19-v1'
EVENTS=('after','before','created','persisted')


def aggregate(rows):
    teams=defaultdict(list)
    for r in rows:teams[r['opponent']].append(r)
    strata={}
    for e in EVENTS:
        clusters=[(len(rs),sum(r['truth'][e]-r['forecast'][e] for r in rs)) for rs in teams.values()]
        rng=random.Random(30991027)
        boot=[]
        for _ in range(10000):
            sample=rng.choices(clusters,k=len(clusters))
            boot.append(1000*sum(v for _,v in sample)/sum(n for n,_ in sample))
        boot.sort()
        forecast=sum(r['forecast'][e] for r in rows);actual=sum(r['truth'][e] for r in rows)
        strata[e]=dict(observed=actual,expected=forecast,errorPer1000=1000*(actual-forecast)/len(rows),
                       teamCluster95=[boot[249],boot[9749]],brier=sum((r['forecast'][e]-r['truth'][e])**2 for r in rows)/len(rows))
    bins=[]
    for lo,hi in ((-1.,0.),(0.,.01),(.01,.05),(.05,.2),(.2,1.)):
        rs=[r for r in rows if lo<r['forecast']['after']<=hi]
        bins.append(dict(lowExclusive=lo,highInclusive=hi,moves=len(rs),expected=sum(r['forecast']['after'] for r in rs),
                         observed=sum(r['truth']['after'] for r in rs),safeAlternative=sum(r['witness']!='-' for r in rs)))
    return dict(moves=len(rows),games=len({r['id'] for r in rows}),teams=len(teams),events=strata,bins=bins,
                withAlternative=sum(r['witness']!='-' for r in rows),
                terminalWithAlternative=sum(r['witness']!='-' and r['truth']['after'] for r in rows))


def main():
    plan=read(ROOT/'benchmarks/plans'/(ID+'.json'));out=ROOT/plan['output']
    assert plan==read(out/'protocol.json') and all(sha(ROOT/f)==h for f,h in plan['hashes'].items())
    assert sha(ROOT/plan['package'])==plan['archiveSha256']
    build=read(out/'build.json')
    assert sha(out/'probe')==build['binary'] and sha(ROOT/'benchmarks/rc1_field_hazard/probe.cpp')==build['cpp']
    assert ZipFile(ROOT/plan['package']).read('native/belief.cpp')==(ROOT/'native/belief.cpp').read_bytes()
    summary=read(out/'summary.json')
    assert summary['closed']==summary['ok']==50 and summary['hash']==sha(out/'receipts.jsonl')
    receipts=[json.loads(s) for s in (out/'receipts.jsonl').read_text().splitlines()]
    assert all(r['ok'] for r in receipts) and len({r['id'] for r in receipts})==len(receipts)==50
    receipts={r['id']:r for r in receipts}
    lanes=read(out/'allocation.json')['lanes']; assert sum(map(len,lanes))==len({c for lane in lanes for c in lane})
    packets={r['id']:r for r in read(ROOT/plan['packets'])}
    prev=ROOT/'results/sketch5-submitted-v5-field-belief-2026-11-19-v2'
    meta=read(ROOT/'data/public-top20-submitted-v5-2026-11-19-v1/manifest.json')
    rows=[]
    for m in meta['games']:
        i=m['id']; s=m['side']; private=packets[i]; d=out/'games'/i
        assert read(d/'command.json')['cpuLane'] in lanes
        res=read(d/'execution.json');assert res['returncode']==0 and res['peakProcessTreeRssBytes']<=8*1024**3
        assert sha(d/'stdout.txt')==receipts[i]['sha256'] and sha(ROOT/m['path'])==m['sha256']
        g=read(ROOT/m['path'])
        if g['reason'] in ('Bot stopped responding','Time forfeit'):g['failedSide']='white' if g['result']=='0-1' else 'black'
        audit_frames(g,None)
        turns=[t for t in private['turns'] if t['move'] is not None]
        old=read(prev/'games'/i/'0/graded.json')['turns']
        raw=(d/'stdout.txt').read_text().splitlines()
        assert len(raw)==len(turns)==receipts[i]['moves']
        sent=[]
        for t in turns: sent.extend(t['views']+['move '+t['move']])
        assert sent==(d/'input.txt').read_text().splitlines()
        b=referee.FowBoard()
        for ply,f in enumerate(g['frames'][1:]):
            mover=b.turn
            move=b.parse_uci(f['move'])
            if mover==(s=='white'):
                t=ply//2; name,n,over,pre,new,hold,witness=raw[t].split()
                n,over,pre,new,hold=map(int,(n,over,pre,new,hold))
                assert (n,over)==(old[t]['count'],old[t]['overflow']) and name==turns[t]['move']==move.uci()
                assert 0<=hold<=pre<=n and 0<=new<=n-pre
                old_action=old[t]['actions'].get(name)
                if old_action is not None:assert old_action[0]==hold+new
                before=b.is_attacked_by(not mover,b.king(mover))
                if witness!='-':
                    other=b.parse_uci(witness)
                    assert other!=move and new+hold>0
                    b.push(other); other_loses=b.is_attacked_by(not mover,b.king(mover)); b.pop()
                    if not over:assert not other_loses
                b.push(move);after=b.is_attacked_by(not mover,b.king(mover))
                truth=dict(before=int(before),after=int(after),created=int(after and not before),persisted=int(before and after))
                counts=dict(before=pre,after=new+hold,created=new,persisted=hold)
                forecast={e:k/n for e,k in counts.items()} if n else None
                if not over:
                    assert n>0
                    for e,k in counts.items():
                        assert (k>0 or not truth[e]) and (k<n or truth[e]), (i,t,e,k,n)
                if after:assert ply+1==len(g['frames'])-1 and g['reason']=='King capturable' and m['points']==0
                rows.append(dict(id=i,opponent=m['opponent'],side=s,ply=ply,move=name,count=n,overflows=over,witness=witness,
                                 truth=truth,forecast=forecast))
            else:b.push(move)
    assert len(rows)==summary['moves']==2527 and sum(r['truth']['after'] for r in rows)==21
    exact=[r for r in rows if not r['overflows']]
    sampled=[r for r in rows if r['overflows'] and r['count']]
    empty=[r for r in rows if not r['count']]
    result=dict(moves=len(rows),empty=len(empty),emptyLosses=sum(r['truth']['after'] for r in empty),
                exact=aggregate(exact),represented=aggregate(exact+sampled),afterOverflow=aggregate(sampled))
    DEST.mkdir(exist_ok=True);save(DEST/'cases.json',rows);save(DEST/'summary.json',result)
    print(json.dumps({k:(v['moves'],v['events']['after']) if isinstance(v,dict) else v for k,v in result.items()}))


if __name__=='__main__':main()
