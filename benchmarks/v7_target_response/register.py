"""Preregister a target-response training corpus with disjoint first-move pairs."""
import hashlib
import json
from pathlib import Path

from benchmarks.v7_fresh_grid.register import fresh_openings

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLANS = ROOT/'benchmarks/plans'
JOB = 'sketch5-v7-target-response-forks-2026-11-27-v1'


def register():
    parent = PLANS/'sketch5-v7-disagreement-reply-depth-forks-2026-11-27-v1.json'
    old = json.loads(parent.read_bytes())
    plan = {k:old[k] for k in ('clock','frozenExperiment','stockfish','modelPython','release',
                                'example','hashes','remoteHashes','resources')}
    historical = ['benchmarks/v8_reply_depth_factorial/study.py','benchmarks/greek_gift_model/build_expert_forks.py',
                  'benchmarks/v6_live_forks/controller.py','benchmarks/v6_live_forks/family.py',
                  'benchmarks/greek_gift_model/expert_choice_study.py','benchmarks/v7_fresh_grid/register.py',
                  'benchmarks/v8_matched_solver_order/study.py','benchmarks/v8_wide_deep_forks/lanes.py',
                  'benchmarks/v8_exchange_plan/study.py']
    for path in [parent,*[ROOT/f for f in historical],*sorted(HERE.glob('*.py')),HERE/'menu.hpp']:
        plan['hashes'][str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    families = {}
    for seed in range(3327400001,3327400040):
        for line in fresh_openings(seed):
            families.setdefault(tuple(line[:2]),line)
        if len(families)>=64:break
    assert len(families)>=64
    origins=[]
    for block,opening in enumerate(list(families.values())[:64]):
        for side in (0,1):
            index = 2*block+side
            origins.append(dict(index=index,block=block,side=side,opening=opening,
                                turn=(5,9,13,17)[(block//4+block%4)%4],
                                split='held-out' if block%4==3 else 'development',
                                seed=3327100001+1024*index,proposalSeed=3327300001+index,
                                futureSeeds=[3329200001+16*index,3329200009+16*index]))
    plan.update(id=JOB,output='results/'+JOB,runner='benchmarks/v7_target_response/study.py',
        baseLaboratory='results/sketch5-v7-expert-choice-forks-2026-11-22-v1',origins=origins,
        qualificationSeed=3330500001,bootstrapSeed=3330500011,
        objective='Maximize outright wins against frozen submitted v7 at 180+2. Fork corpus R0 is a training and identifiability experiment. Draws and losses both have zero win utility.',
        design='64 previously unused prescribed four-ply starts with distinct first white/black move pairs. Both seats per block, own turns 5/9/13/17. Fixed split 48 development and 16 untouched evaluation opening families. At a live v7 decision, compare v7 choice and one alternative drawn with probability 2/3 uniformly among the top four alternatives by prior-weighted cached value and 1/3 uniformly among every legal alternative. Save its assignment probability and all private menu features before asking the target to respond. Both continuations play v7 thereafter. Repeat each pair with a second independent future stream, preserving both players and clocks. A legal alternative can immediately lose. Record it.',
        features='Seven private-search values per action: final solver utility, mean and SD of cached child value over current actual-information roots with group prior times within-group chance, chance destination unseen by defender, captured material/9, immediate terminal loss and win probabilities. A ridge model predicts the alternative minus native outright-win probability from the seven differences, intercept and color interactions. Fixed L2 sum-of-squares penalty 4 on all 16 coefficients. Trained exclusively on reward differences averaged across both paired streams in the 48 development families, no model or threshold selection. Keep ordinary v7 on missing search or predicted gain <=0. Evaluation is on the logged proposal distribution only.',
        gate='Requires audited fixed-work release parity, repeatability and identical cloned continuation; all 128 starts closed, at least 64 enrolled development decisions, at least 24 enrolled held out, zero forfeits or worker errors. A subsequent whole-game pilot requires switching >=8 held-out decisions, >=5 percentage points outright-win gain per scheduled held-out start and positive lower opening-paired 95% bound over 10000 family bootstraps. Report color splits, wins gained and lost, label agreement between repetitions. Count skipped origins as zero incremental impact, never as fabricated terminal outcomes. Do not claim complete game strength. Stop for operational error. The eventual 90% target requires fresh independent full games from both seats.',
        resources={**plan['resources'],'maximumWorkers':32},freeze='No base worker changes or submissions. Research probe off the clock in both arms. All runtime costs charged in later full games.')
    assert plan['baseLaboratory']+'/brain' in plan['remoteHashes']
    with (PLANS/(JOB+'.json')).open('x') as f:
        json.dump(plan,f,indent=2)
        f.write('\n')


if __name__=='__main__':register()
