"""Independent recount for the direct submitted-v5 transfer."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.obscuro_transfer.study import audit_frames


def digest(path):
    with path.open('rb') as f:
        h=hashlib.sha256()
        while b:=f.read(1048576):h.update(b)
        return h.hexdigest()


def review(out):
    plan=json.loads((out/'protocol.json').read_text())
    build=json.loads((out/'build.json').read_text())
    assert digest(out/'obscuro')==build['binary'] and digest(ROOT/plan['original'])==build['frozen']
    assert all(digest(ROOT/k)==h for k,h in plan['hashes'].items())
    assert all(digest(out/'sources'/k)==h for k,h in build['source'].items())
    scores=Counter();failure=Counter();activity=Counter();cases=[];terminal=Counter();seen=set()
    for s in sorted((out/'match').glob('*/spec.json')):
        spec=json.loads(s.read_text());side=spec['color'];seat=int(side=='black')
        seen.add((spec['seed'],side));d=s.parent
        with gzip.open(d/'replay.json.gz','rt') as f:g=json.load(f)
        audit_frames(g,800)
        points={'1-0':1-seat,'0-1':seat,'1/2-1/2':.5}[g['result']]
        scores[points]+=1;terminal[g['reason']]+=1
        failed=g.get('failedSide')
        if failed:
            msg=g.get('privateDiagnostics',{}).get(failed,'')
            reason='empty' if 'Native belief: empty' in msg else g['reason']
            failure[('candidate ' if side==failed else 'opponent ')+reason]+=1
        receipt=json.loads((d/'receipt.json').read_text())
        assert receipt['commands'][side][0].endswith(plan['output']+'/obscuro') and '--deep-reserve' in receipt['commands'][side]
        opponent=('white','black')[1-seat]
        assert receipt['commands'][opponent][0].endswith(plan['original']) and '--deep-reserve' not in receipt['commands'][opponent]
        with gzip.open(d/(side+'.jsonl.gz'),'rt') as f:ts=list(map(json.loads,f))
        moves=[x['move'] for x in g['frames'][1+seat::2]]
        assert [t['move'] for t in ts[:len(moves)]]==moves
        assert all(0<=t['reserveBoards']<=32768 and t['overflowSampleLimit']==262144 for t in ts)
        msg=g.get('privateDiagnostics',{}).get(side,'')
        events=[int(x) for x in re.findall(r'v5-deep-reserve boards=(\d+)',msg)]
        restored=max((t['reserveSuccesses'] for t in ts),default=0)
        starts=max((t['overflowUpdates'] for t in ts),default=0)
        activity['gamesWithRecordedOverflow']+=starts>0
        activity['restoredDecisions']+=restored
        activity['failedAttemptsInStderr']+=events.count(0)
        if events or restored:cases.append(dict(seed=spec['seed'],side=side,stderrEndpoints=events,restored=restored,points=points,reason=g['reason']))
        assert points==json.loads((d/'score.json').read_text())['points']
    assert seen=={(s,c) for s in range(plan['firstSeed'],plan['firstSeed']+12) for c in ('white','black')}
    diag=[json.loads(f.read_text()) for f in sorted((out/'diagnostic').glob('*/score.json'))]
    assert len(diag)==len(plan['cases'])
    return dict(scores=dict(scores),points=sum(k*v for k,v in scores.items()),failures=failure,terminal=terminal,activity=activity,
                affectedGames=cases,historical=diag,binary=build['binary'],frozen=build['frozen'])


if __name__=='__main__':print(json.dumps(review(Path(sys.argv[1])),indent=2))
