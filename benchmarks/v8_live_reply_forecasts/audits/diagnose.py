"""Explain forecast errors using published distributions and the later referee reply."""
import gzip
import json
from pathlib import Path
from statistics import mean, median
import sys


def summarize(folder):
    result=json.loads((folder/'result.json').read_bytes())
    ledger=[json.loads(line) for line in (folder/'forks-closed.jsonl').read_bytes().splitlines()]
    assert all(r['ok'] for r in ledger)
    out={}
    for side,color in enumerate(('white','black')):
        rows=[r['row'] for r in ledger if r['row']['side']==side and r['row']['reason']=='graded']
        assert len(rows)==result[color]['graded']
        high=[]
        missed=[]
        usable=[]
        absent_paths=[]
        for r in rows:
            f=json.loads((folder/'forks'/str(r['index'])/'forecast.json').read_bytes())
            dist=f['models']['full']
            if r['legalFull']==0:
                with gzip.open(folder/'forks'/str(r['index'])/'prefix.json.gz','rt') as stream:
                    trace=json.load(stream)['trace'][-2]
                assert trace['side']==color and trace['choice']==r['move']
                absent_paths.append((r['paths'],trace['positions'],trace['rootWorlds'],
                                     trace['approximateBelief'] or trace['overflowUpdates']>0))
            if max(dist.values())>=.8:high.append(r)
            if r['legalFull']>0 and dist.get(r['reply'],0.)<=.01:
                missed.append(dict(index=r['index'],turn=r['turn'],move=r['move'],seenReply=r['reply'],
                    expectedReply=max(dist,key=dist.get),expectedProbability=max(dist.values()),
                    legalRootMass=r['legalFull'],nativeReplyMass=dist.get(r['reply'],0.)))
            if r['active']:usable.append(r)
        out[color]=dict(graded=len(rows),active=len(usable),highConfidence=len(high),
            highConfidenceTop1=mean(r['scores']['full']['top1'] for r in high) if high else None,
            meanMassAllowingActualReply=mean(r['legalFull'] for r in rows) if rows else None,
            legalButAtMostOnePercent=len(missed),
            actualReplyAbsent=dict(decisions=len(absent_paths),
                medianPositivePaths=median(r[0] for r in absent_paths) if absent_paths else None,
                medianBeliefBoards=median(r[1] for r in absent_paths) if absent_paths else None,
                medianActualHistoryRoots=median(r[2] for r in absent_paths) if absent_paths else None,
                anyReportedApproximationOrOverflow=sum(bool(r[3]) for r in absent_paths)),
            confidentMissExamples=sorted(missed,key=lambda x:(-x['expectedProbability'],x['index']))[:2],
            activeOnly={m:{k:mean(r['scores'][m][k] for r in usable) if usable else None for k in ('brier','probability','top1')}
                        for m in ('native','private','blend','smooth')})
    return out

if __name__=='__main__':
    print(json.dumps(summarize(Path(sys.argv[1])),indent=2))
