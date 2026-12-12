"""Audit the saved example of a newly supplied root, after sealing each real game."""
from pathlib import Path
import json,sys
from collections import Counter
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from referee import FowBoard,observation
from benchmarks.short_stretches.bridge import certify,structural
from benchmarks.compute_slot import compute_slot
def audit(root):
    out={}
    for f in sorted(root.glob('*/replay.json')):
        r=json.loads(f.read_bytes());frames=r['frames']
        track=[FowBoard()]
        for fr in frames[1:]:
            b=track[-1].copy(stack=False);b.push_uci(fr['move']);track.append(b)
        for col in ['white','black']:
            if r[col]!='bridge':continue
            rows=[json.loads(l) for l in (f.parent/(col+'.jsonl')).read_text().splitlines()]
            side=col=='white';own={i:frames[i+1]['move'] for i in range(len(frames)-1) if (i%2==0)==side};views=[fr[col] for fr in frames]
            c=Counter()
            for row in rows:
                path=row.get('certificate');i=row['ply']
                if not path or not row['searchUsed']:continue
                assert certify(path,side,views[:i+1],own)
                wt=FowBoard()
                for u in path:wt.push_uci(u)
                actual=track[i]
                c['savedSearchWitnesses']+=1;c['exactPositionKey']+=structural(wt)==structural(actual)
                c['sameEnemyKing']+=wt.king(not side)==actual.king(not side)
                if views[i][actual.king(not side)]=='?':
                    c['actualKingHidden']+=1;c['correctHiddenKing']+=wt.king(not side)==actual.king(not side)
                # What the opponent could see at the endpoint is a different question from whether we could see it.
                c['matchesOpponentView']+=observation(wt,not side)==observation(actual,not side)
                c['hiddenBoardMismatchesTotal']+=sum(wt.piece_at(s)!=actual.piece_at(s) for s in range(64))
            out[f.parent.name]=dict(c)
    overall=Counter()
    for c in out.values():overall.update(c)
    return dict(scope='one logged supplied root per actual search decision with additions, not all search roots or population truth coverage',games=out,total=dict(overall))
if __name__=='__main__':
    with compute_slot('independent postgame witness audit'):
        dest=Path(sys.argv[1]);v=audit(dest)
        with (dest/'certificate-review.json').open('x') as f:json.dump(v,f,indent=2)
        print(json.dumps(v['total']))
