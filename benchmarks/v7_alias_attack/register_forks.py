"""Seal fresh matched forks only after the independent private activation check."""
import hashlib
import json
from pathlib import Path

from benchmarks.v7_fresh_grid.register import fresh_openings

ROOT=Path(__file__).resolve().parents[2]
PLANS=ROOT/'benchmarks/plans'
HERE=Path(__file__).resolve().parent
JOB='sketch5-v7-alias-attack-forks-2026-11-27-v1'


def register():
    parent=PLANS/'sketch5-v7-target-response-forks-2026-11-27-v1.json'
    local=PLANS/'local-v7-alias-attack-private-replay-2026-11-27-v1.json'
    closed=ROOT/json.loads(local.read_bytes())['output']/'result.json'
    audit=json.loads(closed.read_bytes())
    assert audit['parityDecisions']==8 and len(audit['cases'])==8 and sum(c['switches'] for c in audit['cases'])>0
    previous=json.loads(parent.read_bytes())
    p={k:previous[k] for k in ['clock','frozenExperiment','stockfish','modelPython','release','example',
                                'hashes','remoteHashes','resources','baseLaboratory']}
    for f in [parent,local,closed,HERE/'attack.hpp',HERE/'build.py',HERE/'forks.py',Path(__file__)]:
        p['hashes'][str(f.relative_to(ROOT))]=hashlib.sha256(f.read_bytes()).hexdigest()
    used={tuple(s['opening'][:2]) for s in previous['origins']}
    actor=json.loads((PLANS/'sketch5-v7-target-policy-gradient-2026-11-27-v1.json').read_bytes())
    used.update(tuple(o[:2]) for opens in actor['panels'].values() for o in opens if o)
    openings=[]
    for seed in range(3364000001,3364000121):
        for o in fresh_openings(seed):
            if tuple(o[:2]) not in used:
                openings.append(o);used.add(tuple(o[:2]))
        if len(openings)>=24: break
    assert len(openings)>=24
    origins=[]
    for block in range(48):
        for side in (0,1):
            i=2*block+side
            origins.append(dict(index=i,block=block,side=side,opening=[] if block%2==0 else openings[block//2],
                                seed=3366100001+i*1024,futureSeeds=[3368100001+i*16,3368100009+i*16]))
    p.update(id=JOB,output='results/'+JOB,runner='benchmarks/v7_alias_attack/forks.py',origins=origins,
             ownTurnLimit=45,qualificationSeed=3369900011,bootstrapSeed=3369900023,
             objective='Test the causal change in game points from the first move changed by the private observation-equivalent attack rule against submitted v7.',
             design='96 games to the first actual private switch or end of own turn 45: 48 blocks in both seats, alternating independent natural-start seeds and unused four-ply openings. The challenger can consider every legal move on at most 24 systematically sampled native prior-weighted paths. On each matched simulated defender history and legal menu, compare game-ending king threats with the same distribution over replies: half native solver strategy and half uniform, or all uniform if unavailable. Discount a new immediate win by remaining utility headroom; deduct the larger of aggregate cached-value loss, native solver utility loss or zero. Protect sampled certain wins and avoid newly introduced sampled immediate losses. No source of opponent private input or referee position. No learning. A completed panel must select an action; on deadline retain the native move. At most 60ms extra per eligible search under the real 180+2 clock. No intervention on forced openings or emergency actions.',
             forks='Before the altered move reaches the referee, freeze both live players, including both private histories and bank balances, and seal moves and future seeds. Each continuation uses ordinary v7 from the next decision onward. Both branches pay the actual prefix/probe time. Two matched future streams per move; elapsed-time nondeterminism remains possible. No further use of the intervention on these tails. Unchanged origins contribute zero only to the difference. Do not impute absolute scores for them.',
             gate='All 96 origins and both independent continuations per changed move accounted for; no unresolved switch, clock forfeits, worker failures or hash errors. Report switched-origin W/D/L and points, cost/saved transitions, net gain per all scheduled starts with 95% interval bootstrapped over whole color-paired opening blocks, stratified across natural/varied starts. At least 12 forked origins, +5 percentage points per scheduled start, and positive lower 95% bound to qualify for a fresh affordable whole-game test versus v7. Strength and 85% require independent full-game confirmation and replication. Stop on operational errors; do not re-roll.')
    with (PLANS/(JOB+'.json')).open('x') as f:
        json.dump(p,f,indent=2);f.write('\n')


if __name__=='__main__': register()
