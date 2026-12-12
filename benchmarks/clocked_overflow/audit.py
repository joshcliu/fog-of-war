"""Independently recount official paired results and successful postfork moves."""
import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import statistics


def load(path):
    if path.suffix=='.gz':
        with gzip.open(path,'rt') as f:return json.load(f)
    return json.loads(path.read_text())


def audit(out):
    totals=defaultdict(Counter);changes=Counter();cases=defaultdict(list)
    clock_transitions=Counter();modes=Counter();last_loss_policy=Counter();last_win_policy=Counter()
    wall=defaultdict(list);overshoots=[];max_queue=[];evidence=[]
    for file in sorted(out.glob('pairs/*/score.json')):
        row=load(file);assert row['ok']
        snap=load(file.parent/'fork.json')
        seat=int(snap['focal']=='black');forkply=snap['ply']
        arms={};ends={}
        for arm in ('ordinary','clocked'):
            g=load(file.parent/(arm+'.json.gz'));ends[arm]=g['outcome'];end=ends[arm]
            score=({'1-0':1-seat,'0-1':seat,'1/2-1/2':.5})[end['result']]
            lab={1:'W',0:'L',.5:'D'}[score];arms[arm]=lab;totals[arm][lab]+=1
            published=next(a for a in row['arms'] if a['arm']==arm)
            assert (published['points'],published['failedSide'],published['reason'])==(score,end['failedSide'],end['reason'])
            bank=list(snap['clocks']);clocked_rows=[]
            for i,t in enumerate(g['trace'][forkply:],start=forkply):
                j=int(t['side']=='black');frame=g['frames'][i+1]
                assert i==t['ply'] and frame['move']==t['move'] and frame['clocks'][j]>=0
                elapsed=bank[j]+2-frame['clocks'][j];assert elapsed>=-2e-6
                assert abs(bank[1-j]-frame['clocks'][1-j])<2e-6
                if j==seat:
                    wall[arm].append(elapsed)
                    if arm=='clocked':
                        mode=t['clockPolicy'];modes[mode]+=1
                        assert (mode=='full')==(t['clockQueue']==0)
                        assert (t['positions']==0)==(mode=='privateFallback')
                        assert mode!='witnesses' or 0<t['positions']<=256
                        overshoots.append(t['clockSliceSeconds']-t['clockAllowance'])
                        clocked_rows.append(t)
                bank=frame['clocks']
            if arm=='clocked':
                if clocked_rows and end['reason']=='King capturable':
                    (last_loss_policy if lab=='L' else last_win_policy)[clocked_rows[-1]['clockPolicy']]+=1
                max_queue.append(max((t['clockQueue'] for t in clocked_rows),default=0))
                evidence.append((row['seed'],arm,len(clocked_rows),sum(t['clockPolicy']=='privateFallback' for t in clocked_rows)))
            if end['failedSide']==snap['focal']:totals[arm][end['reason']]+=1
        direction=arms['ordinary']+' to '+arms['clocked'];changes[direction]+=1
        cases[direction].append(row['seed'])
        flagged=[ends[a]['failedSide']==snap['focal'] and ends[a]['reason']=='Time forfeit' for a in ('ordinary','clocked')]
        clock_transitions[str(tuple(flagged))]+=1
        if any(flagged):
            cases[f"clock {flagged[0]}->{flagged[1]}: {direction}"].append(row['seed'])
    def stats(x):
        return dict(median=statistics.median(x),p90=sorted(x)[int(.90*(len(x)-1))],max=max(x)) if x else {}
    return dict(pairs=sum(changes.values()),outcomes=totals,transitions=changes,cases=cases,flagPairs=clock_transitions,
                sources=modes,lastPolicyInKingLosses=last_loss_policy,lastPolicyInKingWins=last_win_policy,successfulMoveSeconds={k:stats(v) for k,v in wall.items()},
                positiveSliceOverrunSeconds=stats([max(0,x) for x in overshoots]),
                maximumPendingOperationsByGame=stats(max_queue), mostFallbackTurns=sorted(evidence,key=lambda r:r[-1],reverse=True)[:3])


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('results',type=Path)
    print(json.dumps(audit(ap.parse_args().results),indent=2))
