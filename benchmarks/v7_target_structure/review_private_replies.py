"""Use the withheld rival history after scoring to audit transferred predictions."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

from benchmarks.v7_target_structure.private_reply_index import SIDES, ROOT, digest, read_game, write


def transcript(frames, side, depth):
    # Equality compares the actual strings and actions, independently of the index's digest.
    return tuple((f[SIDES[side]],f['move'] if i and (i-1)%2==side else None)
                 for i,f in enumerate(frames[:depth+1]))


def audit(plan):
    output = ROOT/plan['output']
    result = json.loads((output/'result.json').read_bytes())
    assert digest(output/'predictions.json')==result['sealedPredictions']
    predictions = {(r['seed'],r['ply']):r for r in json.loads((output/'predictions.json').read_bytes())}
    library = defaultdict(Counter)
    original_moves = defaultdict(set)
    for case in plan['train']:
        frames = read_game(case)
        for ply in range(min(2*plan['turns'],len(frames)-1)):
            action = frames[ply+1]['move']
            original_moves[transcript(frames,ply%2,ply)].add(action)
            if ply+2<len(frames):
                key = transcript(frames,1-ply%2,ply+1)
                library[key][action,frames[ply+2]['move']]+=1
    cases = []
    test = {case['seed']:case for case in plan['evaluate']}
    for row in result['cases']:
        if row['ply']<2 or row['directCount'] or not row['matched']:
            continue
        ply = row['ply']
        frames = read_game(test[row['seed']])
        action = frames[ply+1]['move']
        reply = frames[ply+2]['move']
        assert (action,reply)==(row['action'],row['actual'])
        focal = transcript(frames,ply%2,ply)
        defender = transcript(frames,1-ply%2,ply+1)
        training = library.get(defender,{})
        other = Counter({pair:n for pair,n in training.items() if pair[0]!=action})
        f = predictions[row['seed'],ply]
        cases.append(dict(seed=row['seed'],ply=ply,move=action,reply=reply,
                     absentEvenIncludingTerminal=action not in original_moves[focal],
                     actualDefenderOccurrences=sum(training.values()),differentMoveOccurrences=sum(other.values()),
                     rivalGaveActualReplyAfterDifferentMove=sum(n for (a,b),n in other.items() if b==reply),
                     differentExamples=[dict(previous=a,reply=b,count=n) for (a,b),n in other.most_common()],
                     probabilityBefore=f['direct'].get(reply,0.),probabilityAfter=f['transferred'].get(reply,0.),
                     observedGain=row['direct']-row['transferred']))
    assert len(cases)==result['newActions']['queries']
    write(output/'transfer-review.json',dict(queries=len(cases),
          focalMoveUnseen=sum(r['absentEvenIncludingTerminal'] for r in cases),
          actualDefenderKnown=sum(r['actualDefenderOccurrences']>0 for r in cases),
          trueAlternative=sum(r['differentMoveOccurrences']>0 for r in cases),
          trueAlternativeWithActualReply=sum(r['rivalGaveActualReplyAfterDifferentMove']>0 for r in cases),
          cases=cases))


if __name__=='__main__':
    audit(json.loads(Path(sys.argv[1]).read_bytes()))
