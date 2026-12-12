"""Recount all outcomes from game frames and check the boundary and telemetry."""
from collections import Counter
import gzip
import json
from pathlib import Path
import statistics
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.paper_clock.study import sha,stats


def load(path):
    with (gzip.open(path,'rt') if path.suffix=='.gz' else path.open()) as f:return json.load(f)


def category(failed,side):
    if not failed:return 'board'
    return 'focalForfeit' if failed==side else 'opponentForfeit'


def main(out):
    protocol=load(out/'protocol.json'); exceptions=[]
    build=load(out/'build.json');assert build['binary']==sha(out/'brain')
    for file,digest in build['sources'].items():assert digest==sha(out/'sources'/file)
    fresh=[];archived={};fresh_policies=Counter();flags=Counter();examples=[]
    cases={c['seed']:c for c in protocol['cases']}
    for f in sorted(out.glob('*/*/spec.json')):
        spec=load(f);stage=spec['stage'];row=dict(spec)
        g=load(f.parent/'replay.json.gz');audit_frames(g,12 if stage=='safety' else 10000)
        side=row['color'];seat=int(side=='black');res=g['result'];failed=g.get('failedSide')
        points=.5 if res=='1/2-1/2' else float((res=='0-1')==bool(seat))
        row.update(points=points,result=res,reason=g['reason'],failedSide=failed,ok=True)
        saved=f.parent/'score.json'
        if saved.exists():
            reported=load(saved)
            assert all(row[k]==reported[k] for k in row)
            row=reported
        receipt=load(f.parent/'receipt.json')
        assert receipt['brain']==build['binary'] and receipt['frozen']==protocol['remoteHashes'][protocol['original']]
        code=load(f.parent/'worker/execution.json')['returncode']
        by_side={}
        for col in ('white','black'):
            z=f.parent/(col+'.jsonl.gz')
            stream=gzip.open(z,'rt') if z.exists() else (f.parent/(col+'.jsonl')).open()
            with stream:by_side[col]=list(map(json.loads,stream))
            actual=[frame['move'] for frame in g['frames'][1+int(col=='black')::2]]
            telemetry=[t['move'] for t in by_side[col]]
            assert telemetry[:len(actual)]==actual[:len(telemetry)]
            assert len(actual)-1<=len(telemetry)<=len(actual)+int(failed==col)
        trace=by_side[side]
        if code or not saved.exists():
            err=(f.parent/'worker/stderr.txt').read_text()
            assert stage=='continuation' and code and not saved.exists()
            assert "all(t.get('decisionSource')=='prefix' for t in ts[:n])" in err
            old=load(ROOT/cases[row['seed']]['path'])
            other=('white','black')[1-seat]
            other_moves=old['frames'][1+(1-seat)::2]
            assert old['frames']==g['frames'] and failed==side
            assert len(by_side[other])==len(other_moves)-1
            assert all(t['decisionSource']=='prefix' for t in trace+by_side[other])
            assert len(trace)==len(old['frames'][1+seat::2])
            # Referee recorded this exact final forced action and its two views.
            assert g['frames'][-1]['move']==other_moves[-1]['move']
            exceptions.append(dict(id=row['id'],missingSide=other,acceptedMove=g['frames'][-1]['move']))
            row.update(boundary=len(old['frames'])-1,reserveRestores=0,firstPolicy=None,policies={})
        moves=[t['move'] for t in g['frames'][1+seat::2]]
        assert [r['move'] for r in trace[:len(moves)]]==moves[:len(trace)]
        if stage=='safety':continue
        if stage=='match':
            assert receipt['roles'][1-seat]=='frozen'
            fresh.append(row);fresh_policies.update(row['policies'])
            if failed:flags[category(failed,side)+':'+g['reason']]+=1
            continue
        seed=row['seed'];old=load(ROOT/cases[seed]['path']);n=len(old['frames'])-1
        assert n==row['boundary'] and n%2==seat and g['frames'][:n+1]==old['frames']
        if 'trace' in old:prior=[t for t in old['trace'] if t['side']==side]
        else:
            with gzip.open(ROOT/cases[seed]['trace'],'rt') as past:prior=list(map(json.loads,past))
        assert [(t['positions'],t['overflowUpdates']) for t in trace[:len(prior)]]==[(t['positions'],t['overflowUpdates']) for t in prior]
        after=trace[len(old['frames'][1+seat::2]):]
        action=g['frames'][n+1]['move'] if len(g['frames'])>n+1 else None
        archived.setdefault(seed,{})[row['arm']]=dict(points=points,failed=failed,reason=g['reason'],
            ending=category(failed,side),postPlies=len(g['frames'])-1-n,move=action,restored=row['reserveRestores'],
            firstPolicy=row['firstPolicy'],policies=row['policies'],bank=g['frames'][n]['clocks'][seat],
            endingMoves=[x['move'] for x in g['frames'][max(n+1,len(g['frames'])-4):]])
        if after and row['arm']=='candidate':
            examples.append(dict(seed=seed,first=action,policy=after[0]['decisionSource'],
                laterSearch=sum(r['decisionSource']=='search' for r in after[1:]),restores=row['reserveRestores']))
    assert len(fresh)==50 and len({(r['seed'],r['color']) for r in fresh})==50
    assert len(archived)==11 and all(set(a)=={'plain','candidate'} for a in archived.values())
    assert {r['seed'] for r in fresh}==set(range(protocol['firstSeed'],protocol['firstSeed']+25))
    table={}
    for reason in ('clock','recover','all'):
        pairs=[a for s,a in archived.items() if reason=='all' or cases[s]['mode']==reason]
        table[reason]=dict(candidateWDL=[sum(a['candidate']['points']==b for a in pairs) for b in (1,.5,0)],
            controlWDL=[sum(a['plain']['points']==b for a in pairs) for b in (1,.5,0)],
            newWins=sum(a['plain']['points']==0 and a['candidate']['points']==1 for a in pairs),
            newDraws=sum(a['plain']['points']==0 and a['candidate']['points']==.5 for a in pairs),
            dropped=sum(a['plain']['points']>a['candidate']['points'] for a in pairs),
            delta=sum(a['candidate']['points']-a['plain']['points'] for a in pairs),
            candidateForfeits=sum(a['candidate']['ending']=='focalForfeit' for a in pairs))
    return dict(fresh=stats(fresh),freshWDL=[sum(r['points']==x for r in fresh) for x in (1,.5,0)],auditExceptions=exceptions,freshFailures=flags,freshPolicies=fresh_policies,
                freshGamesWithReserve=sum(r['maxReserve']>0 for r in fresh),
                freshRestoredGames=sum(r['reserveRestores']>0 for r in fresh),cases=archived,groups=table,examples=examples)


if __name__=='__main__':
    result=main(Path(sys.argv[1]))
    with Path(sys.argv[2]).open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({k:result[k] for k in ('fresh','freshWDL','freshFailures','groups')}))
