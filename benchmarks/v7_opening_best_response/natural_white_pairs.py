"""Audit points when identical v7 seeds naturally choose e4 in one run and d4 in another."""
import json
from pathlib import Path
import random
import statistics

from benchmarks.v7_target_structure import twin_histories as archive


def run():
    data=json.loads(archive.OUTPUT.read_bytes())
    first={r['seed']:r for r in data['decisions'] if r['mode']=='natural' and r['ply']==0}
    blocks=[b for b in data['blocks'] if b['prefix']==0]
    assert len(first)==len(blocks)==150
    rows=[]
    for b in blocks:
        record=first[b['seed']]
        if set(record['actions'])!={'e2e4','d2d4'}:
            continue
        assert b['firstDivergence']==1 and len(b['results'])==2
        scores={m:{'1-0':1.,'1/2-1/2':.5,'0-1':0.}[out] for m,out in zip(record['actions'],b['results'],strict=True)}
        rows.append(dict(seed=b['seed'],cohort=b['source'],e4=scores['e2e4'],d4=scores['d2d4'],
                         reasons=b['reasons'],iterations=record['iterations'],actions=record['actions']))
    diffs=[r['e4']-r['d4'] for r in rows]
    rng=random.Random(3471300001)
    bootstrap=sorted(statistics.mean(rng.choices(diffs,k=len(diffs))) for _ in range(10000))
    cohorts={}
    for name in archive.NAMES:
        group=[r for r in rows if r['cohort']==name]
        cohorts[name]=dict(pairs=len(group),e4=sum(r['e4'] for r in group),d4=sum(r['d4'] for r in group))
    archive.write(archive.ROOT/'results/local-v7-natural-e4-d4-pairs-2026-11-27.json',
          dict(archive=archive.digest(archive.OUTPUT),script=archive.digest(Path(__file__).resolve()),
               method='Post hoc analysis of the 150 audited Linux natural-start seed pairs. White and Black have identical release, time control, seat and seeds between the two games. Include pairs with exactly one e4 and one d4. White chose its move endogenously in normal timed search; timing can change all later decisions as well. This historical subset includes earlier diagnostic cohorts and is observational.',
               seedPairs=len(blocks),eligible=len(rows),e4=sum(r['e4'] for r in rows),d4=sum(r['d4'] for r in rows),
               e4WDL=[sum(r['e4']==v for r in rows) for v in (1.,.5,0.)],
               d4WDL=[sum(r['d4']==v for r in rows) for v in (1.,.5,0.)],meanDifference=statistics.mean(diffs),
               paired95=[bootstrap[249],bootstrap[9749]],byCohort=cohorts,rows=rows))


if __name__=='__main__':
    run()
