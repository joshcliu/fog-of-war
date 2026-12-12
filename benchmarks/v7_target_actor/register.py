"""Register the entire training sequence and its independent comparison before playing."""
import hashlib
import json
from pathlib import Path

from benchmarks.v7_fresh_grid.register import fresh_openings

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
PLANS=ROOT/'benchmarks/plans'
JOB='sketch5-v7-target-policy-gradient-2026-11-27-v1'


def register():
    parent=PLANS/'sketch5-v8-wide-sighting-checkpoint-2026-11-27-v1.json'
    plan=json.loads(parent.read_bytes())
    common=('clock','release','modelPython','stockfish','frozenExperiment','resources','readinessAttempts',
            'hashes','remoteHashes')
    p={k:plan[k] for k in common}
    previous=PLANS/'sketch5-v7-target-response-forks-2026-11-27-v1.json'
    used={tuple(s['opening'][:2]) for s in json.loads(previous.read_bytes())['origins']}
    openings=[]
    for seed in range(3341200001,3341200081):
        for o in fresh_openings(seed):
            prefix=tuple(o[:2])
            if prefix not in used:
                used.add(prefix)
                openings.append(o)
        if len(openings)>=74:
            break
    assert len(openings)>=74
    panels={}
    for stage, half in [('safety',2),('train1',16),('train2',16),('train3',16),('evaluate',24)]:
        panels[stage]=[o for i in range(half) for o in ([],openings.pop(0))]
    p.update(id=JOB,output='results/'+JOB,runner='benchmarks/v7_target_actor/study.py',
        probeSeed=3340100093,bootstrapSeed=3340100097,opponents=['v7'],
        stageSeeds={s:3342000001+i*3000000 for i,s in enumerate(panels)},panels=panels,
        purpose='Learn a multi-turn stochastic move policy from full-game points against the exact submitted v7 at 180+2. Inference has only the agent private search. Independent of the one-decision R0 rule.',
        design='24 short roster safety fixtures at normal clock, 384 training games, then 288 fresh assessment games. Half of blocks at each stage start naturally, half from distinct unused four-ply scripts. Both colors per block. Two independent policy and engine streams per training opening and color. No holdout feedback into weights or participation. Evaluate final learned actor, same randomized actor before training, and frozen v7 control against unmodified v7 on identical seeds, colors, time controls, isolation and openings. Natural-start blocks are independent seed pairs at the same initial position. Scripted first move-pairs disjoint across stages and from R0.',
        actor='Every completed ordinary search with 25ms headroom emits seven private root features per legal move. Each move has support except for a sampled certain loss when an alternative avoids it, or on detection of a sampled certain win. Base mass .80 to native if eligible, .19 to the union of top four utility and cached-value moves, .01 to all eligible moves, renormalize. Conditional log-linear weights change the move distribution across the whole trajectory, including native preference, hidden destinations, material, risk, color and phase. Use the same sampled policy for training and evaluation. Prefixes and emergency moves use native v7. No referee truth or opponent inputs. Separate seeded action sampler. Include policy inference/diagnostics in the real game clock.',
        optimization='Initialize 15 shared parameters to zero. Three successive on-policy batches of 128. Per opening/color group accumulate 0.5 times the two-return difference times the difference in sums of log-probability gradients. Average groups equally, multiply by 4 and cap step L2 norm at 0.8. Reward 1/.5/0. Always retain final trained weights. No parameter selection on evaluation.',
        gate='Verify compiled native parity on eight private decisions. Safety requires changes in both seats and no forfeits. Stop and preserve any stage with forfeits or worker errors. Never re-roll. Fresh whole-game confirmation only if learned scores >=60% over its 96 games and both paired 95% lower bounds vs native and untrained are positive. A passed screen requires subsequent 400-game and independent replication for the actual 85% objective.',
        resources={**p['resources'],'maximumWorkers':40})
    for f in [parent,previous,*HERE.glob('*.py'),HERE.parent/'v7_target_response/menu.hpp',
              HERE.parent/'v6_live_forks/controller.py']:
        p['hashes'][str(f.relative_to(ROOT))]=hashlib.sha256(f.read_bytes()).hexdigest()
    with (PLANS/(JOB+'.json')).open('x') as stream:
        json.dump(p,stream,indent=2);stream.write('\n')


if __name__=='__main__':
    register()
