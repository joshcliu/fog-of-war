"""Measure all-move target-query cost from legal acting-seat inputs."""
from collections import Counter
from pathlib import Path
import random
from statistics import median
import sys
import time

from benchmarks.v7_shadow_reply import forecast as shadow, study as corpus
from benchmarks.v7_fixed_opponent import rollout_audit as audit

ROOT = audit.ROOT
ID = 'local-v7-private-sibling-queries-2026-11-27-v1'
OUT = ROOT/'results'/ID
PLAN = ROOT/'benchmarks/plans'/(ID+'.json')
PARENT = ROOT/'benchmarks/plans/local-v7-private-shadow-replies-2026-11-27-v1.json'


def register():
    parent = audit.read(PARENT)
    pins = {str(path.relative_to(ROOT)):audit.digest(path) for path in
            (Path(__file__).resolve(),Path(shadow.__file__),Path(corpus.__file__),
             Path(audit.groups.__file__),Path(audit.__file__),PARENT, audit.OUT/'result.json')}
    for case in parent['test']:
        rel=case['source']
        assert parent['pins'][rel]==audit.digest(ROOT/rel)
        pins[rel]=parent['pins'][rel]
    audit.write(PLAN,dict(id=ID,pins=pins,seed=parent['seed'],test=parent['test'],
        rule='Rebuild the same 32 previously evaluated private histories, retaining at most 48 histories and drawing six weighted parent trajectories with the original independent sampler seeds. Enumerate all current legal candidates separately on every positive-mass drawn world. Report candidate-world pairs, different legal menus across compatible worlds, exact reply inputs per parent and exact complete defender transcripts across parents. Count terminal cases separately. An input includes every hypothetical defender sight, own move, final legal menu, and the same assumed bank and search configuration, with a separate cache per decision and per target seed. Only compare playable candidates common to the sampled action menus. Check that removing every referee board, actual hidden move, opponent sight and both clocks preserves all player inputs. No engine queries or strengthened-bot claim in this dry run.',
        gate='At least 24 origins with compatible histories and at least 20% reduction in distinct required calls versus one call per live action and sampled parent. If achieved, compare one dedicated sample for each sibling versus using the same query budget for an empirical distribution shared within each exposed defender input. Measure the resulting forecast on independently seeded replies. Record per-origin coverage and the number of required calls even if it is too large to use on every turn.'))


def count(seat,views,own,cfg_seed,i):
    started=time.monotonic()
    paths=shadow.reconstruct(seat,views,own,48,cfg_seed+i)
    panel=shadow.draw(paths,6,random.Random(cfg_seed+1000+i))
    menus=[{m.uci() for m in audit.referee.fow_moves(path.board)} for path in panel]
    common=set.intersection(*menus) if menus else set()
    bare=local=term=0
    transcripts=set()
    for path in panel:
        groups,ended=audit.groups.siblings(path.board,Counter(path.repetitions))
        term+=len(common & ended.keys())
        for inp,moves in groups.items():
            live=common.intersection(moves)
            if live:
                bare+=len(live)
                local+=1
                transcripts.add((path.views+(inp.view,),path.own+(None,),inp.legal))
    assert bare+term==len(common)*len(panel) and len(transcripts)<=local<=bare
    return dict(paths=len(paths),parents=len(panel),common=len(common),differentMenus=any(m!=common for m in menus),
                actionWorlds=bare,perParent=local,queries=len(transcripts),terminals=term,
                preparationSeconds=time.monotonic()-started)


def run():
    plan=audit.read(PLAN)
    assert all(audit.digest(ROOT/k)==v for k,v in plan['pins'].items())
    OUT.mkdir(exist_ok=False)
    try:
        rows=[]
        for i,case in enumerate(plan['test']):
            frames=corpus.frames(case['source'])
            ply,side=case['ply'],case['seat']
            views,own=corpus.private_inputs(frames,side,ply)
            private=[{side:f[side]} for f in frames[:ply+1]]
            for j in range(int(side=='black'),ply,2):
                private[j+1]['move']=frames[j+1]['move']
            assert corpus.private_inputs(private,side,ply)==(views,own)
            rows.append(dict(index=i,seat=side,**count(side,views,own,plan['seed'],i)))
        audit.write(OUT/'origins.json',rows)
        total=lambda k:sum(r[k] for r in rows)
        used=[r for r in rows if r['parents']]
        result=dict(protocol=audit.digest(PLAN),origins=len(rows),supported=len(used),
            sampledParents=total('parents'),livePairs=total('actionWorlds'),terminalPairs=total('terminals'),
            withinParent=total('perParent'),fullHistoryQueries=total('queries'),
            differentMenus=total('differentMenus'),medianQueriesOnSupported=median(r['queries'] for r in used),
            maximumQueries=max(r['queries'] for r in rows),reduction=1-total('queries')/total('actionWorlds'),
            medianPreparationSeconds=median(r['preparationSeconds'] for r in rows))
        result['passes']=len(used)>=24 and result['reduction']>=.20
        audit.write(OUT/'result.json',result)
        print(result)
    except BaseException as error:
        audit.write(OUT/'failure.json',dict(error=repr(error)))
        raise


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        run()
