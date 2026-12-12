"""Freeze outcome-blind cases and sources before the streaming diagnostic."""
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.public_policy.rollout_data import select
from benchmarks.public_policy.learning_data import read,save,sha


def main():
    identity='sketch5-streaming-rollouts-2026-11-14-v1'
    inputs=ROOT/'benchmarks/private_rollouts/stream-inputs-20261114-v1'
    inputs.mkdir(exist_ok=False)
    with (ROOT/'results/.source-slot.lock').open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with compute_slot('register-streaming-rollout-diagnostic'):
            consumed=read(ROOT/'benchmarks/public_policy/context-consumed-20261113.json')['selected']
            consumed+=read(ROOT/'results/sketch5-short-context-policy-2026-11-13-v1/selection.json')['selected']
            save(inputs/'consumed.json',dict(selected=consumed))
            plan=dict(id=identity,status='registered',registeredAt=datetime.now(timezone.utc).isoformat(),
                python='.venv-attacker-v1/bin/python',resourceProfile='learning-rss-v1',
                runner='benchmarks/private_rollouts/stream_study.py',output='results/'+identity,
                wallSeconds=1800,workers=16,cpus=list(range(32,48)),gpus=[],
                library='results/sketch5-history-native-2026-11-13-v2/history_rules.so',
                cache='data/public-top20-2026-11-13-v3',consumedSelection=str((inputs/'consumed.json').relative_to(ROOT)),
                selectionSeed=2111241001,minimumPlies=50,splitGames={'diagnostic':24},contractSeed=2111242001,
                hypothesis='Keeping certified private histories between turns improves availability of rollout inputs versus cold reconstruction under the same marginal turn allowance. Prior maintenance compute is separately charged and reported, not treated as free.',
                target='Uniform legal hidden moves, observed own actions as interventions, all supplied prefixes live. No lookahead, learned model, new sampling prior or recovery. Both controls use the same finite filter and random seed; completed states must match.',
                diagnostic='24 fresh outcome-blind game families,12 per color. Maintain128 histories at every own decision through48/49plies with1second belief allowance. Audit at8/9,24/25,48/49. Cold control gets1second at each audit query. Each available belief gets1second including preparation for up to128 balanced four-action six-ply private rollouts with explicit analytic continuations and zero live cutoff reward.',
                gates='All provenance/private/rules/deadline checks. At least12/24 late stream completions; at least12 more completed audit queries than cold; at least32 rollout rounds on90% of completed streaming beliefs; actual-placement coverage no lower than cold, measured only after outputs are sealed. All four criteria; no automatic games or training.',
                limits='16 pinned CPU lanes32-47,64GiB aggregateRSS,1800seconds.1second belief and1second preparation+search per query,0.5second bounded-call overhead tolerance. No GPUs. Every exhausted/incomplete belief counts. No discarded or repeated cases. Preserve failures,stop for infrastructure/provenance errors.',
                interpretation='Authentic transcript interface/availability diagnostic, not strength, equal-total-game-compute comparison, calibrated posterior or equilibrium search. Analytic rollout behavior differs from uniform past-action prior by explicit modeling choice; no learned-policy coherence claim.',
                stoppingRule='Complete all24streams unless integrity/infrastructure failure. Failed gate means no playing integration; new hypothesis requires new protocol/seeds. No arena/default/package change.',
                releaseSha256=sha(ROOT/'dist/fogitos-selected-2026-11-13.zip'))
            selection=select(ROOT,plan);save(inputs/'selection.json',selection)
            jobs=[]
            for i,game in enumerate(selection['selected']):
                raw=read(ROOT/game['path']);side='white' if i%2==0 else 'black';last=48 if side=='white' else 49
                frames=raw['frames'][:last+1]
                private=dict(side=side,observations=[f[side] for f in frames],
                    ownMoves={str(f['ply']):f['move'] for f in frames[1:] if (f['ply']%2==1)==(side=='white')},liveEndpoint=True)
                path=inputs/f'private-{i:02d}.json';save(path,private)
                jobs.append(dict(id=f'stream-{i:02d}',private=str(path.relative_to(ROOT)),privateSha256=sha(path),
                    truth=game['path'],truthSha256=game['sha256'],family=game['family'],
                    output=f"results/{identity}/streams/stream-{i:02d}",library=plan['library'],
                    particles=128,seed=2111243001+i,rolloutSeed=2111244001+1000*i,
                    queries=[8,24,48] if side=='white' else [9,25,49],beliefSeconds=1.,searchSeconds=1.))
            plan['jobs']=jobs
            paths=['research/history_particles.py','research/history_particles_native.py','research/private_rollouts.py',
                'research/streaming_private_belief.py','benchmarks/private_rollouts/register_stream.py',
                'benchmarks/private_rollouts/stream_study.py','benchmarks/history_particles/review.py',
                'benchmarks/belief_value/data.py','benchmarks/compute_slot.py',
                'vendor/mit-starter/referee.py','vendor/mit-starter/uniform_random.py',
                'scripts/remote_compute.py','scripts/remote_worker.py','scripts/remote_streaming_rollouts.py',
                'scripts/remote_streaming_rollouts_status.py','scripts/learning/streaming_rollouts_worker.py',
                'scripts/learning/process_tree.py',plan['library'],
                'results/sketch5-history-native-2026-11-13-v2/build.json',
                'benchmarks/public_policy/rollout_data.py','benchmarks/public_policy/learning_data.py',
                'benchmarks/history_particles/surrogate_data.py',plan['cache']+'/manifest.json',plan['cache']+'/plan.json']
            paths += [str(p.relative_to(ROOT)) for p in inputs.glob('*.json')]+[g['path'] for g in selection['selected']]
            plan['hashes']={p:sha(ROOT/p) for p in sorted(set(paths))}
            target=ROOT/'benchmarks/plans'/f'{identity}.json';save(target,plan)
            print(json.dumps(dict(protocol=str(target),selected=len(jobs),hashes=len(plan['hashes']),eligibleFamilies=selection['eligibleFamilies'])))


if __name__=='__main__':main()
