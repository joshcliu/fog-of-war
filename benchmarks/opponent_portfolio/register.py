"""Select balanced private search decisions blind to referee positions and results."""
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.belief_value.data import read,save,sha
from benchmarks.opponent_portfolio.policy import challenger


def select(corpus, excluded):
    games=[s for s in read(corpus/'protocol.json')['games'] if s['split']=='train' and
           s['opponent']=='selfplay' and s['index'] not in excluded]
    rng=random.Random(2111451381)
    rng.shuffle(games)
    cases=[]
    for s in games:
        side='white' if len(cases)%2==0 else 'black'
        folder=corpus/f"game-{s['index']:04d}"
        path=folder/side/'private-rpc.jsonl'
        for item in map(json.loads,path.open()):
            r=item['value']
            if item['direction']!='output' or 'row' not in r or not 36<=r['ply']<=70:
                continue
            row=r['row']
            if row['source']!='search' or not row['enumerationComplete'] or len(set(row['roots']))<8:
                continue
            alt=challenger(row,r['legal'])
            if not alt:
                continue
            assert row['move']==r['move'] and math.isfinite(row['seconds'] if 'seconds' in row else r['seconds'])
            stream=read(folder/(side+'-private.json'))
            turn=stream['decisions'][str(r['ply'])]
            assert turn['move']==r['move'] and stream['observations'][r['ply']]==r['observation']
            seed=int.from_bytes(hashlib.sha256((side+r['observation']+r['move']+alt).encode()).digest()[:8],'big')
            cases.append(dict(index=len(cases),parent=s['index'],side=side,ply=r['ply'],view=r['observation'],
                              legal=r['legal'],actions=[r['move'],alt],rootSeconds=turn['seconds'],
                              roots=sorted(set(row['roots'])),rootSeed=seed,searchValues=row['kingGuard']['values']))
            break
        if len(cases)==16:
            return cases
    raise RuntimeError('Insufficient eligible parents')


def main():
    uid='sketch5-opponent-portfolio-2026-11-14-v1'
    previous=read(ROOT/'benchmarks/plans/sketch5-emergency-handoff-2026-11-14-v1.json')
    corpus=ROOT/previous['corpus']
    excluded={x['parent'] for x in previous['branches']}
    diagnostic=read(ROOT/'results/private-reply-value-development-2026-11-14.json')
    excluded.update(row['game'] for row in diagnostic['rows'])
    cases=select(corpus,excluded)
    assert len({c['parent'] for c in cases})==16 and sum(c['side']=='white' for c in cases)==8
    jobs=[]
    for c in cases:
        for repeat in range(2):
            seed=2111453000+100*c['index']+10*repeat
            for opponent in ('release','pressure','historical'):
                for action in (0,1):
                    jobs.append(dict(case=c['index'],opponent=opponent,action=action,repeat=repeat,seed=seed))
    random.Random(2111451771).shuffle(jobs)
    for idx,j in enumerate(jobs):
        j['index']=idx
    src=[p for p in previous['hashes'] if p.startswith(('benchmarks/continuation_value/',
         'benchmarks/continual_search/startup_admission','benchmarks/compute_slot','benchmarks/belief_value/data',
         'benchmarks/private_teacher/collect','scripts/remote_compute','scripts/remote_worker','scripts/learning/process_tree','vendor/'))]
    src+=['agent/belief.py','agent/policy.py','benchmarks/private_reply_value/probe.py',
          'scripts/learning/opponent_portfolio_worker.py','scripts/remote_opponent_portfolio.py']
    src+=['benchmarks/opponent_portfolio/'+s+'.py' for s in ('policy','continuation','register','study','review')]
    pins={str((ROOT/previous['payload']/'package-manifest.json').relative_to(ROOT)):
          sha(ROOT/previous['payload']/'package-manifest.json')}
    for c in cases:
        folder=corpus/f"game-{c['parent']:04d}"
        for file in ('referee.json','white-private.json','black-private.json',c['side']+'/private-rpc.jsonl'):
            pins[str((folder/file).relative_to(ROOT))]=sha(folder/file)
    plan=dict(id=uid,status='registered',registeredAt=datetime.now(timezone.utc).isoformat(),output='results/'+uid,
        runner='benchmarks/opponent_portfolio/study.py',resourceProfile='learning-rss-v1',
        **{k:previous[k] for k in ('python','nativePython','payload','corpus')},
        resources=dict(maximumWorkers=24),gpus=[],wallSeconds=5400,branchWallSeconds=600,maxSuffixPlies=384,
        hashes={p:sha(ROOT/p) for p in src},remoteHashes=pins,cases=cases,branches=jobs,
        design='Blind selection: first eligible search in plies 36–70 in shuffled, disjoint training families, alternating seats. Original move and strongest alternative by recorded search value with no greater sampled immediate king loss and within 0.2 search value. Completed positive belief with >=8 distinct roots. No future moves or referee positions used to select actions. All chosen parents new to the two preceding targeted studies.',
        estimator='Both estimates score the same maximum of eight distinct roots, two actions and five plies, with the same 150ms soft budget. Control always uses visible capture-first. Portfolio uses capture on even roots and a king-pursuing private opponent on odd roots. Acting side uses capture-first after forced move. Adopt alternative only if mean gap >=0.03 and >=4 completed paired roots. Timed work may overrun by a root pair; measure elapsed and require p95 <=180ms. FEN roots omit historical repetitions; retain suffix repetitions. Root weights uniform over distinct recorded FENs, not posterior estimates. Pressure-only is descriptive. Seal choices before continuation evaluation.',
        experiment='Actual archived referee position, clocks, both private transcripts and exact repetitions. Force both moves separately and then continue as the cold reconstructed frozen release facing frozen search, same pressure policy, or the separately held-out historical visible agent. All matched treatments share restore seed, starting position and charge the recorded root decision time. Realized wall time charged on subsequent decisions. Cold restoration and synthetic shortlist are off-clock, so this is a conditional development diagnostic. The proposed deployed selector must later reserve time inside normal search.',
        gate='All branches integrity-checked; no runtime/clock failures, or censoring. Exclude complete parent if any cold restore is empty. >=12 complete independent parents. Portfolio changes >=3 parent choices vs single and gains >=0.0625 average continuation points vs BOTH single and keeping original on held-out historical opponent, nonnegative gain vs each comparator in each repeat, and no pooled point regression against either search or pressure vs original. p95 per-arm estimate <=180 ms. This only qualifies independent unseen-family verification and an integrated same-clock screen. Descriptive style reversals use strict mean signs and are separately reported for each repeat.')
    save(ROOT/'benchmarks/plans'/(uid+'.json'),plan)
    print('Registered',len(cases),'families and',len(jobs),'continuations')


if __name__=='__main__':
    main()
