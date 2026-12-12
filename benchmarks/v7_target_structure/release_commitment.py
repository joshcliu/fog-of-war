"""Measure v7's final move rule in archived native logs, independently of the challenger."""
from collections import Counter
import gzip
import json
import math
from pathlib import Path

from benchmarks.v7_target_structure import twin_histories as archive

OUT=archive.ROOT/'results/local-v7-release-commitment-2026-11-27.json'


def run():
    source=json.loads(archive.OUTPUT.read_bytes())
    by_side={s:Counter() for s in ('white','black')}
    phases={s:Counter() for s in ('turns1to8','turns9to24','turns25on')}
    for name,pin in source['pins'].items():
        path=archive.ROOT/name
        if path.name not in ('white.jsonl.gz','black.jsonl.gz'):
            continue
        assert archive.digest(path)==pin
        side=path.name.split('.')[0]
        with gzip.open(path,'rt') as f:
            for row in map(json.loads,f):
                if row['decisionSource']!='search':
                    continue
                policy=row['strategy']
                play=row['move']
                assert 0<len(policy)<=3 and play in policy and math.isclose(sum(policy.values()),1.,abs_tol=1e-7)
                hard=row['pmax']>0.
                if hard:
                    assert len(policy)==1 and policy[play]==1.
                turn=row['decision']
                phase='turns1to8' if turn<=8 else ('turns9to24' if turn<=24 else 'turns25on')
                for cell in (by_side[side],phases[phase]):
                    cell.update(searches=1,hardRegime=int(hard),publishedPure=int(len(policy)==1),
                                playedModal=int(policy[play]==max(policy.values())))
    n=sum(r['searches'] for r in by_side.values())
    assert n==52756
    archive.write(OUT,dict(input=archive.digest(archive.OUTPUT),source=archive.digest(Path(__file__)),
        bySide=by_side,byPhase=phases,searches=n,hardRate=sum(r['hardRegime'] for r in by_side.values())/n,
        interpretation='Logged searches only. A pure published policy can also arise in the safe mixing regime. These are realized commitment rates, not an opponent-side forecast of the winning move.'))


if __name__=='__main__':
    run()
