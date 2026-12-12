"""Verify the three matched opening continuations directly from their replays."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys

from benchmarks.greek_gift_model.expert_choice_study import audit_frames
from benchmarks.v7_opening_best_response.pawn_break_forks import ARMS, ROOT, digest, summary, write


def review(plan):
    out = ROOT/plan['output']
    result = json.loads((out/'result.json').read_bytes())
    rows = []
    wdl = defaultdict(Counter)
    examples = {}
    for i,case in enumerate(plan['cases']):
        assert digest(ROOT/case['source'])==case['sha256']
        scores = {}
        for arm in ARMS:
            folder = out/f'{i}-{arm}'
            row = json.loads((folder/'receipt.json').read_bytes())
            with gzip.open(folder/'game.json.gz','rt') as stream:
                g = json.load(stream)
            frames = g['frames']
            assert row['seed']==case['seed'] and row['arm']==arm and row['opening']==case['first']
            assert [f['clocks'] for f in frames[1:3]]==case['clocks']
            assert [f['move'] for f in frames[1:4]]==[case['first'],'d7d5' if arm=='d5' else 'c7c5',row['whiteSecond']]
            assert row['afterBlackViewChanged']==(frames[1]['white']!=frames[2]['white'])
            assert row['plies']==len(frames)-1
            assert g['outcome']==row['outcome'] and g['outcome']['failedSide'] is None
            audit_frames(dict(frames=frames,**g['outcome']),800)
            value={'0-1':1.,'1-0':0.,'1/2-1/2':.5}[g['outcome']['result']]
            assert value==row['points']
            wdl[arm][{1.:'wins',.5:'draws',0.:'losses'}[value]]+=1
            scores[arm]=value
            rows.append(row)
        if scores['c5']!=scores['d5']:
            examples.setdefault(case['first'],dict(origin=i,scores=scores))
    assert summary(rows,plan)==result['summary']
    assert sorted(rows,key=lambda r:(r['seed'],r['arm']))==sorted(result['games'],key=lambda r:(r['seed'],r['arm']))
    write(out/'replay-review.json',dict(verifiedGames=len(rows),matchedStarts=len(plan['cases']),
          wdl=wdl,examples=examples))


if __name__=='__main__':
    review(json.loads(Path(sys.argv[1]).read_bytes()))
