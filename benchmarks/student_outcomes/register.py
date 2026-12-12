"""Freeze a one-update pilot before collecting fresh on-policy decisions."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.belief_value.data import sha,save

def main():
    old=json.loads((ROOT/'benchmarks/plans/sketch5-private-teacher-2026-11-14-v2.json').read_text())
    winner=json.loads((ROOT/'results/sketch5-private-teacher-fit-2026-11-14-v1/selection.json').read_text())['validationWinner']
    contract='results/local-student-outcomes-contracts-2026-11-14-v2/contracts.json'
    assert json.loads((ROOT/contract).read_text())['passed']
    uid='sketch5-student-outcomes-2026-11-14-v1'
    # Assign folds by block so every fold contains every opponent and both colors.
    styles=('release','mirror','capture','mirror')
    games=[dict(index=i,studentWhite=i%2==0,seed=237140001+10*(i//2),
          split='train' if i<192 else 'validation',opponent=styles[(i//2)%4],
          fold=(i//8)%4) for i in range(256)]
    seeds={g['seed']+offset for g in games for offset in (0,1)}
    def integer_values(data):
        if type(data) is int: yield data
        elif isinstance(data,dict):
            for value in data.values():yield from integer_values(value)
        elif isinstance(data,list):
            for value in data:yield from integer_values(value)
    for previous in (ROOT/'benchmarks/plans').glob('*.json'):
        assert seeds.isdisjoint(integer_values(json.loads(previous.read_text()))),previous
    files=set(old['hashes']) | {contract,'research/selfplay/model.py','research/selfplay/bot.py',
          'research/selfplay/private.py','scripts/remote_student_outcomes.py','scripts/learning/student_outcomes_worker.py'}
    files.update(str(p.relative_to(ROOT)) for p in (ROOT/'benchmarks/student_outcomes').glob('*.py'))
    plan=dict(id=uid,status='registered',registeredAt=datetime.now(timezone.utc).isoformat(),
        runner='benchmarks/student_outcomes/study.py',resourceProfile='learning-rss-v1',gpus=[],
        python='.venv-attacker-v1/bin/python',nativePython=old['python'],payload=old['payload'],
        model=winner['checkpoint'],remoteHashes={**old['remoteHashes'],winner['checkpoint']:winner['sha256']},
        hashes={name:sha(ROOT/name) for name in sorted(files)},output='results/'+uid,games=games,
        resources=dict(maximumWorkers=24),wallSeconds=3600,gameWallSeconds=900,maxPlies=768,
        ridge=20.,actorLearningRate=.0001,bootstrapSeed=237149991,
        hypothesis='Pre-action board information plus private memory may estimate returns more accurately than the same features with a private observation board. A better control variate could improve private actor learning; game strength is separate.',
        population='One-quarter frozen v5 using its authentic private RPC and 180+2. One-half frozen mirror; one-quarter private capture heuristic. Both seats balanced within each split. Only the designated student contributes training decisions.',
        comparison='Identical 192 on-policy episodes, paired by color and seed. Train four game-block-disjoint ridge baselines per arm; equal features and penalty, pre-action recurrent memory, opponent ID, ply, side, and 4x4 piece counts from private view or full position. Monte Carlo terminal rewards, no bootstrapping. Fit final critic on all 192 for 64 held-out returns. One common-initialization actor-head gradient update per arm; encoder/memory and sampling policy fixed during collection. No truth in acting or submission.',
        admission='Require complete legal terminal games and exact private action/likelihood replay with absolute logp tolerance 2e-5. At least ten wins and ten losses among training families. Abort on infrastructure failure or censoring, retain files, no rerolls.',
        criterion='Primary full minus private terminal-return MSE, averaged per validation game with opponent-stratified paired-color 95% bootstrap upper bound below zero. Report by opponent. Passing warrants fresh full-game candidate versus private-control evaluation; neither arm promoted or submitted. A negative result closes this specific privileged summary as a reason to prefer that arm.',
        benchmark='Diagnostic training and variance proxy only. Fresh matches with the selected search checkpoint and an independently held-out historical opponent must demonstrate actual playing strength before release.')
    save(ROOT/'benchmarks/plans'/(uid+'.json'),plan)

if __name__=='__main__':main()
