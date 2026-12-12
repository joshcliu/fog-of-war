"""After all forks close, compare predicted replies with the next archived move."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[3]


def audit(folder):
    plan=json.loads((folder/'protocol.json').read_bytes())
    result=json.loads((folder/'result.json').read_bytes())
    rows=[json.loads(line) for line in (folder/'forks-closed.jsonl').read_bytes().splitlines()]
    assert len(rows)==len(plan['origins']) and all(r['ok'] for r in rows)
    report={}
    for side,color in enumerate(('white','black')):
        counts=Counter()
        matched=[]
        for entry in rows:
            r=entry['row']
            if r['side']!=side:continue
            probe=r.get('probe',{})
            if not probe:continue
            counts['reproducedAction']+=1
            if 'archivedReplies' not in probe:continue
            counts['pricedBothMoves']+=1
            counts['twoPlausibleReplies']+=int(probe['disagreement'])
            first,alternate=probe['estimatedValues']
            counts['alternativeAheadByMargin']+=int(alternate-first>=.03-1e-9)
            with gzip.open(ROOT/r['folder']/'replay.json.gz','rt') as f:
                frames=json.load(f)['frames']
            before=2*(r['turn']-1)+side
            assert frames[before+1]['move']==r['move']
            if before+2>=len(frames):
                counts['noRecordedReply']+=1
                continue
            reply=frames[before+2]['move']
            mass=probe['archivedReplies']
            prob=mass.get(reply,0.)
            counts['graded']+=1
            counts['inModeledReplies']+=int(prob>0)
            counts['atLeast20pct']+=int(prob>=.20-1.e-8)
            counts['topReplyIncludingTies']+=int(prob>0 and prob>=max(mass.values())-1.e-8)
            matched.append(prob)
        reasons=result[color]['reasons']
        report[color]={'scheduled':result[color]['scheduled'],'forked':reasons.get('forked',0),
                       'archivedRepliesGraded':dict(counts),
                       'meanMassOfPlayedReply':sum(matched)/len(matched) if matched else None}
    return report


if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
