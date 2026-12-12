"""Register distillation only after the complete teacher cohort passes audit."""
import argparse
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.private_teacher.fit_study import read, sha, write


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--review', type=Path, required=True)
    parser.add_argument('--gpus', required=True, help='Two available physical GPU indices')
    parser.add_argument('--cpu-lane', action='append', required=True, help='Four logical CPUs; provide twice')
    args = parser.parse_args()
    identity = 'sketch5-private-teacher-fit-2026-11-14-v1'
    gpus = [int(x) for x in args.gpus.split(',')]
    lanes = [[int(x) for x in lane.split(',')] for lane in args.cpu_lane]
    assert len(set(gpus)) == 2 and len(gpus) == 2
    assert len(lanes) == 2 and all(len(set(lane)) == 4 and len(lane) == 4 for lane in lanes)
    assert not set(lanes[0]) & set(lanes[1])
    review_path = args.review.resolve()
    assert review_path.is_relative_to(ROOT / 'results')
    collection = ROOT / 'results/sketch5-private-teacher-2026-11-14-v2'
    with (ROOT / 'results/.source-slot.lock').open('a+') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with compute_slot('register-private-teacher-fit'):
            review = read(review_path)
            assert review['passed'] and not review['qualificationOnly'] and review['collectionGames'] == 512
            assert read(collection / 'collection.json')['dataGate']
            assert not read(collection / 'terminal.json')['failed']
            assert read(collection / 'inputs-before.json') == read(collection / 'inputs-after.json')
            original = read(collection / 'protocol.json')
            assert all(sha(ROOT / p) == h for p, h in original['hashes'].items())
            contracts = [
                'results/local-private-teacher-fit-contracts-2026-11-14-v1/contracts.json',
                'results/local-private-teacher-deployment-contracts-2026-11-14-v1/contracts.json',
                'results/local-private-teacher-fit-review-contracts-2026-11-14-v1/contracts.json']
            assert all(read(ROOT / p)['passed'] for p in contracts)
            plan = dict(id=identity, kind='private-teacher-fit', status='registered',
                registeredAt=datetime.now(timezone.utc).isoformat(),
                python='.venv-attacker-v1/bin/python', resourceProfile='learning-rss-v1',
                runner='benchmarks/private_teacher/fit_study.py', output='results/' + identity,
                collection=str(collection.relative_to(ROOT)), collectionReview=str(review_path.relative_to(ROOT)),
                gpus=gpus, cpuLanes=lanes, wallSeconds=7200, fitWallSeconds=5400, evaluationWallSeconds=600,
                trainingSeeds=[2111310001, 2111310002], memorySize=128, epochs=32, batchStreams=4,
                learningRate=.0003, weightDecay=.0001, valueWeight=.25,
                offlineThresholds=dict(nllRatio=.8, minimumPostOpeningDecisions=500,
                    postOpeningTop3=.6, cpuP99Seconds=.1, cpuMaximumSeconds=.5),
                hypothesis='A recurrent policy distilled from one capable frozen search teacher can retain useful private-history action quality without requiring explicit nonempty board hypotheses. This is a competence/latency gate, not a claim that cloning beats its teacher.',
                architecture='Frozen existing 23-plane private-event CNN and 128-unit GRU. Every private observation and executed own move updates memory, including emergency actions; only eligible final teacher moves are cross-entropy targets. Full sequences, no truncated or cached training hidden states.',
                valueSemantics='Terminal teacher-game return initializes the value head with weight .25. Censored games have no value target. This head is neither qualified nor used as a counterfactual student rollout evaluator.',
                splits='Use exactly the registered 384 train/64 validation/64 test whole-game families. Both player streams stay in the same split. No public data or past failed models.',
                selection='For each seed, choose lowest validation NLL across 32 epochs, ties earlier epoch. Freeze both choices and the validation-only seed winner before opening test. Both seeds must pass every offline gate. Test outcomes never choose between seeds.',
                deployment='Existing CPU private-stream model loader and sequential inference. Sample normalized learned softmax with no uniform proposal floor. No search, fallback, hand-coded tactical override or release change.',
                resources='Two concurrent fits, one selected GPU and four logical CPUs each, one Torch CPU thread,24GiB GPU-memory limit each. Sequential CPU heldout replay on a pinned lane; parent compute/source ownership and128GiB aggregate RSS watchdog. Resource check before launch; do not alter other users processes.',
                stoppingRule='Preserve any training, provenance, deployment-parity or latency failure. No checkpoint reroll or extra epochs. Offline failure means no playing or rollout integration. A pass permits a separately preregistered fresh game study and independent model audit; no automatic game launch, promotion or upload.',
                releaseSha256=sha(ROOT / 'dist/fogitos-selected-2026-11-13.zip'))
            source = [
                'benchmarks/private_teacher/fit.py', 'benchmarks/private_teacher/fit_study.py',
                'benchmarks/private_teacher/heldout.py', 'benchmarks/private_teacher/register_fit.py',
                'benchmarks/private_teacher/fit_contracts.py', 'benchmarks/private_teacher/deployment_contracts.py',
                'benchmarks/private_teacher/fit_review.py',
                'benchmarks/private_teacher/review.py', 'benchmarks/compute_slot.py',
                'benchmarks/belief_value/data.py', 'research/selfplay/model.py', 'research/selfplay/private.py',
                'research/selfplay/sequence_batched.py', 'research/selfplay/bot.py',
                'vendor/mit-starter/uniform_random.py', 'scripts/remote_compute.py', 'scripts/remote_worker.py',
                'scripts/remote_private_teacher_fit.py', 'scripts/remote_private_teacher_fit_status.py',
                'scripts/learning/private_teacher_fit_worker.py', 'scripts/learning/process_tree.py']
            evidence = [review_path, *[ROOT / p for p in contracts],
                        *[collection / name for name in ('protocol.json', 'collection.json', 'terminal.json',
                                                        'inputs-before.json', 'inputs-after.json')]]
            for spec in original['games']:
                folder = collection / f"game-{spec['index']:04d}"
                evidence.extend(folder / name for name in ('result.json', 'white-private.json', 'black-private.json'))
            plan['hashes'] = {p: sha(ROOT / p) for p in source}
            plan['hashes'].update({str(p.relative_to(ROOT)): sha(p) for p in evidence})
            # Data already exist on Sketch5: upload only new code/review/plan,
            # then verify the full hash inventory remotely before fitting.
            plan['uploadFiles'] = source + contracts + [str(review_path.relative_to(ROOT))]
            path = ROOT / 'benchmarks/plans' / (identity + '.json')
            write(path, plan)
            print(json.dumps(dict(plan=str(path), pins=len(plan['hashes']), games=512, seeds=plan['trainingSeeds'])))


if __name__ == '__main__':
    main()
