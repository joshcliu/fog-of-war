"""Turn a qualified Black private-opening rule into prospective whole-game evidence."""
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import random
from statistics import mean
import sys
import time

from benchmarks.v6_live_forks.controller import make_controller
from benchmarks.v7_opening_best_response import black_disagreement, black_exact_reply, defended_matches as matches


base=matches.study
PARENTS={'outcomes':black_disagreement,'replies':black_exact_reply}
ID='local-v7-black-private-opening-games-2026-11-27-v1'
PLAN=base.PLANS/(ID+'.json')
OUT=base.ROOT/'results'/ID


def register():
    pins={}
    for parent in PARENTS.values():
        pins.update(json.loads(parent.PLAN.read_bytes())['pins'])
    for f in (Path(__file__).resolve(),matches.PLAN,Path(matches.__file__).resolve(),base.PLAN,
              black_disagreement.PLAN,black_exact_reply.PLAN):
        pins[str(f.relative_to(base.ROOT))]=base.digest(f)
    base.write(PLAN,dict(id=ID,pins=pins,parents={k:v.PLAN.name for k,v in PARENTS.items()},
        seeds=[3531100001+2048*i for i in range(20)],orderSeed=3531200001,bootstrap=3531300001,
        design='For each qualified Black private rule play 40 fresh 180+2 full games, equally many in both seats from the standard starting position. Compare all against the same 40 color-and-seed matched ordinary submitted v7 self-play controls. Exact same release-source v7 Mac opponent, engine, models, worker settings, referee and clocks. Two independent timed lanes. Randomize within each seed block. No forced prefix. Use the sealed parent tables, honor their horizon, change at most one private Black decision and audit that White never changes. Include cases where no rule activates. Run every eligible arm. Identical frozen players share one set of games. Preserve any partials, stop on error or forfeit, no retries.',
        gate='Each candidate needs 24/40 points or more, at least five actual Black substitutions, positive matched Black advantage, zero forfeits, and a strictly positive matched overall lower bootstrap bound at the 1.25th percentile, accounting for up to two candidates. Report both seats, W/D/L, actual swap count, paired 95% interval and points on reached Black seeds. This is a development screen. Any passing bot still needs independent frozen evaluation before checkpoint qualification.'))


def job(arguments):
    seed,seat,arm,config,table,source=arguments
    # Each process sets the output path for the existing hash-and-clock-audited
    # full-game runner. All arms share the same control games.
    matches.OUT=OUT/arm
    return matches.match(None,config,table,make_controller(source) if source else None,
                         seed,seat,'ordinary' if arm=='ordinary' else 'candidate')


def run():
    p=json.loads(PLAN.read_bytes())
    base_config=json.loads(base.PLAN.read_bytes())
    assert all(base.digest(base.ROOT/k)==v for k,v in p['pins'].items())
    if not all((parent.OUT/'result.json').is_file() for parent in PARENTS.values()):
        raise RuntimeError('parent results are incomplete')
    OUT.mkdir(exist_ok=False)
    configurations={}
    receipts={}
    aliases={}
    seen={}
    for arm,parent in PARENTS.items():
        result_file=parent.OUT/'result.json'
        qualifies=json.loads(result_file.read_bytes())['qualifies']
        receipts[arm]=dict(parent=base.digest(result_file),qualifies=qualifies)
        if not qualifies:continue
        policy=parent.OUT/'policy.json';player=parent.OUT/'player.py'
        frozen=json.loads((parent.OUT/'frozen.json').read_bytes())
        assert frozen['policy']==base.digest(policy) and frozen['player']==base.digest(player)
        source=player.read_text()
        table=json.loads(policy.read_bytes())
        turns=2 if arm=='replies' else json.loads(parent.PLAN.read_bytes())['turns']
        assert table['black'] and not table['white'] and source==base.make_player(table,turns)
        receipts[arm].update(player=base.digest(player),policy=base.digest(policy),turns=turns)
        if frozen['player'] in seen:
            aliases[arm]=seen[frozen['player']]
            continue
        seen[frozen['player']]=arm
        configurations[arm]=(dict(base_config,turns=turns),table,source)
    base.write(OUT/'admission.json',dict(parents=receipts,aliases=aliases,protocol=base.digest(PLAN)))
    if not configurations:
        base.write(OUT/'result.json',dict(played=0,reason='neither historical policy qualified'))
        return
    configurations['ordinary']=(base_config,{},None)
    for arm in configurations:(OUT/arm).mkdir()
    os.environ.update(matches.scorer_env(base.ROOT,sys.executable),FOW_PRIOR_MODEL=str(base.ROOT/base_config['model']),
                      OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
    rows={}
    try:
        with ProcessPoolExecutor(max_workers=2) as pool:
            for seed in p['seeds']:
                tasks=[(seed,seat,arm,*v) for arm,v in configurations.items() for seat in (0,1)]
                random.Random(p['orderSeed']+seed).shuffle(tasks)
                futures=[pool.submit(job,t) for t in tasks]
                try:
                    for task,future in zip(tasks,futures,strict=True):
                        seat,arm=task[1:3]
                        row=future.result()
                        assert not row['outcome']['failedSide'] and (seat==1 or not row['switches'])
                        rows[(seed,seat,arm)]=row
                except BaseException:
                    for future in futures:future.cancel()
                    raise
                base.write(OUT/f'block-{seed}.json',[dict(policy=a,**rows[seed,s,a]) for a in configurations for s in (0,1)])
    except BaseException as exc:
        base.write(OUT/'failure.json',dict(error=repr(exc),readReceipts=len(rows)))
        raise
    arms={}
    for arm in configurations:
        points=[v['points'] for (seed,seat,a),v in rows.items() if a==arm]
        group=arms[arm]=dict(points=sum(points),wdl=[points.count(x) for x in (1,.5,0)],
            colors={s:sum(rows[z,i,arm]['points'] for z in p['seeds']) for i,s in enumerate(base.SIDES)},
            forfeits=0)
        if arm=='ordinary':continue
        diffs=[[rows[z,s,arm]['points']-rows[z,s,'ordinary']['points'] for s in (0,1)] for z in p['seeds']]
        rng=random.Random(p['bootstrap'])
        pairs=[mean(d) for d in diffs]
        boot=sorted(mean(rng.choices(pairs,k=len(pairs))) for _ in range(10000))
        reached=[z for z in p['seeds'] if rows[z,1,arm]['switches']]
        group.update(pairedGain=mean(pairs),paired95=[boot[249],boot[9749]],correctedLower=boot[124],
                     activatedBlack=len(reached),reachedPoints=[sum(rows[z,1,a]['points'] for z in reached)
                                                               for a in (arm,'ordinary')])
        group['qualifies']=sum(points)>=24 and len(reached)>=5 and sum(d[1] for d in diffs)>0 and boot[124]>0
    base.write(OUT/'result.json',dict(played=len(rows),arms=arms,aliases=aliases))


if __name__=='__main__':
    if sys.argv[1:]==['register']:register()
    elif sys.argv[1:] in ([],['wait']):
        if sys.argv[1:]:
            while not all((s.OUT/'result.json').exists() for s in PARENTS.values()):
                if any((s.OUT/'failure.json').exists() for s in PARENTS.values()):
                    raise SystemExit('parent failure requires review')
                time.sleep(15)
        with base.compute_slot(ID):run()
    else:raise SystemExit('use register, wait, or no arguments')
