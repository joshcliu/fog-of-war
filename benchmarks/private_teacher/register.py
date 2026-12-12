"""Freeze a complete teacher-data cohort before any native game is launched."""
from datetime import datetime,timezone
import fcntl
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.belief_value.data import save,sha


def main():
    identity='sketch5-private-teacher-2026-11-14-v2'
    with (ROOT/'results/.source-slot.lock').open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with compute_slot('register-private-teacher-v1'):
            contracts=ROOT/'results/local-private-teacher-contracts-2026-11-14-v1/contracts.json'
            assert json.loads(contracts.read_text())['passed']
            old=json.loads((ROOT/'benchmarks/plans/sketch5-continuation-value-2026-11-12-v3.json').read_text())
            games=[]
            for i in range(512):
                style='selfplay' if i%8<6 else 'capture' if i%8==6 else 'uniform'
                split='train' if i<384 else 'validation' if i<448 else 'test'
                games.append(dict(index=i,family=f'private-teacher-{i:04d}',split=split,
                    seed=2111280001+10*i,opponent=style,teacherWhite=(i//8)%2==0,maximumPlies=384))
            plan=dict(id=identity,status='registered',registeredAt=datetime.now(timezone.utc).isoformat(),
                python=old['python'],payload=old['payload'],remoteHashes=old['remoteHashes'],
                resourceProfile='learning-rss-v1',runner='benchmarks/private_teacher/collect.py',
                output='results/'+identity,wallSeconds=14400,gameWallSeconds=1200,
                resources=dict(maximumWorkers=32),gpus=[],games=games,
                qualification=[dict(index=i,family=f'qualification-{i}',split='qualification',
                    seed=2111271001+10*i,opponent='selfplay' if i==0 else 'capture',teacherWhite=i==0,maximumPlies=24) for i in range(2)],
                hypothesis='A consistent strong teacher supplies usable private-history imitation targets for a standalone actor, unlike heterogeneous public move-proposal labels. This stage qualifies data only; it cannot establish that distillation improves strength.',
                teacher='Byte-frozen selected v5/local, arena v4 release through the already-qualified actor_v3 private RPC. Normal dynamic move budget and 180+2 clocks. Final guarded move is the target, not an uncommitted search distribution.',
                target='Full private observation stream, own executed actions and privately derived legal set only. Policy labels only for book/search/search_checkpoint decisions. All emergency and baseline decisions remain in the causal history but are excluded from imitation labels. Referee truth remains in a separate audit file. Terminal outcome may later initialize a critic but is not a policy input or a matched student continuation value.',
                split='384 train,64 validation,64 test whole games; both sides of a game stay together. Every8games:6 teacher selfplay,1 teacher/capture,1 teacher/uniform; baseline teacher colors alternate by block. No public replay reuse, outcome-based selection, model fitting or test selection in this collection stage.',
                gates='Local private transport/audit contracts; then two separate24ply native private-protocol qualification games. All512 collection games must finish or be explicitly censored at384plies; no runtime/clock/provenance failures. At least400 terminal games,10000 eligible teacher decisions,2000 labels atply40or later,and80%of teacher decisions eligible. Every failure/censor retained. Independent closed audit before training.',
                resourcesDescription='Up to32parallel games,each4logicalCPUs across2physical cores in one NUMA node,selected from read-only availability.12GiB per-lane admission estimate and32GiB host reserve;128GiB aggregate RSS watchdog,4hour cohort cap,1200second per-game cap. Two simultaneous native initializations; unchanged teacher startup/turn deadlines. No GPU for collection.',
                stoppingRule='Stop new admissions on any worker/integrity failure; preserve active/completed evidence and never reroll. Data gate failure means no fitting. Data pass permits a separately registered two-seed recurrent private-policy training/qualification study, not a submitted bot or automatic strength games.',
                trainingDesign='Next stage only: existing 23-plane private-event GRU actor, final teacher-action cross entropy and separately labelled teacher-return value initialization. No uniform proposal floor in playing policy. Grouped train/validation/test,validation-only model selection,CPU inference checks,then fresh games if qualified. Strong-opponent population training follows a useful distilled actor; not launched by this protocol.',
                releaseSha256=sha(ROOT/'dist/fogitos-selected-2026-11-13.zip'))
            paths=['benchmarks/private_teacher/collect.py','benchmarks/private_teacher/contracts.py','benchmarks/private_teacher/register.py',
                'benchmarks/continuation_value/actor_v3.py','benchmarks/continuation_value/worker_v3.py','benchmarks/continuation_value/study_v3.py',
                'benchmarks/continual_search/startup_admission.py','benchmarks/compute_slot.py','benchmarks/belief_value/data.py',
                'vendor/mit-starter/referee.py','vendor/mit-starter/uniform_random.py',
                'scripts/remote_compute.py','scripts/remote_worker.py','scripts/remote_private_teacher.py',
                'scripts/remote_private_teacher_status.py','scripts/learning/private_teacher_worker.py','scripts/learning/process_tree.py',
                str(contracts.relative_to(ROOT))]
            plan['hashes']={p:sha(ROOT/p) for p in paths}
            target=ROOT/'benchmarks/plans'/f'{identity}.json';save(target,plan)
            print(json.dumps(dict(protocol=str(target),hashes=len(plan['hashes']),games=len(games),teacherRelease=plan['releaseSha256'])))


if __name__=='__main__':main()
