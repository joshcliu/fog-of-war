"""Registered reduced-input policy comparison, separate from any playing bot."""
import argparse, json, multiprocessing, os, platform, sys, time, traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.public_policy.learning_data import read, save, sha, identifier
from benchmarks.public_policy.private_stream import export_actor
from benchmarks.public_policy.foundation_review import audit_game, privacy_controls
from benchmarks.public_policy.rollout_data import select
from benchmarks.public_policy.context_contracts import run as contracts
from benchmarks.public_policy.context_fit import fit, evaluate
from research.short_context_policy import ARMS


def progress(path, **value):
    temporary = path.with_suffix('.tmp'); temporary.write_text(json.dumps(value)); temporary.replace(path)


def initialize(queue):
    os.sched_setaffinity(0, {queue.get()})


def collect(job):
    game = job['game']; root = Path(job['root']); out = root/job['output']; out.mkdir(exist_ok=False)
    assert sha(root/game['path']) == game['sha256']; raw = read(root/game['path'])
    exports = {s: export_actor(raw, s) for s in ('white', 'black')}
    audit = audit_game(raw, exports)
    privacy = [privacy_controls(raw, s, exports[s]) for s in ('white', 'black')]
    rows = []
    for side in ('white', 'black'):
        for item in exports[side]:
            rows.append(dict(metadata=dict(game=game['id'], group=game['family'], split=game['split'],
                             side=side, teacher=raw[side+'PlayerId']), **item))
    save(out/'rows.json', rows)
    result = dict(game=game, rows=len(rows), audit=audit, privacy=privacy,
                  path=str((out/'rows.json').relative_to(root)), sha256=sha(out/'rows.json'))
    save(out/'summary.json', result); return result


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', required=True, type=Path); args = parser.parse_args()
    plan = read(args.plan); out = ROOT/plan['output']; out.mkdir(exist_ok=False); began = time.monotonic()
    try:
        with compute_slot(plan['id']):
            assert {p:sha(ROOT/p) for p in plan['hashes']} == plan['hashes']; save(out/'inputs-before.json', plan['hashes'])
            import torch
            from benchmarks.public_policy.learning_fit import setup
            setup(); os.sched_setaffinity(0, {plan['cpus'][0]})
            save(out/'runtime.json', dict(python=sys.version, torch=torch.__version__, platform=platform.platform(),
                 load=os.getloadavg(), cpus=plan['cpus'], gpus=plan['gpus'], workers=plan['workers'],
                 startedAt=datetime.now(timezone.utc).isoformat()))
            selection = select(ROOT, plan); save(out/'selection.json', selection)
            progress(out/'progress.json', stage='private-export', completed=0, total=len(selection['selected']))
            (out/'collection').mkdir(); ctx = multiprocessing.get_context('spawn'); queue = ctx.Queue()
            for cpu in plan['cpus']: queue.put(cpu)
            collected = []
            with ProcessPoolExecutor(max_workers=plan['workers'], mp_context=ctx, initializer=initialize, initargs=(queue,)) as pool:
                futures = [pool.submit(collect, dict(game=g, root=str(ROOT), output=str((out/'collection'/g['id']).relative_to(ROOT)))) for g in selection['selected']]
                for future in as_completed(futures):
                    collected.append(future.result()); progress(out/'progress.json', stage='private-export', completed=len(collected), total=len(futures))
            collected.sort(key=lambda c:c['game']['id']); save(out/'collection.json', collected)
            (out/'data').mkdir(); splits = {s:[] for s in plan['splitGames']}
            for item in collected:
                assert sha(ROOT/item['path']) == item['sha256']; splits[item['game']['split']].extend(read(ROOT/item['path']))
            for split, rows in splits.items():
                rows.sort(key=identifier); assert len({identifier(r) for r in rows}) == len(rows)
                save(out/'data'/f'{split}.json', rows)
            save(out/'data-summary.json', {s:dict(rows=len(r), groups=len({x['metadata']['group'] for x in r})) for s,r in splits.items()})
            save(out/'contracts.json', contracts(plan['contractSeed'], splits['train']))
            jobs = []
            for arm in ARMS:
                for seed in plan['modelSeeds']:
                    i = len(jobs)
                    jobs.append(dict(root=str(ROOT), output=str((out/f'{arm}-{seed}').relative_to(ROOT)), data=str((out/'data').relative_to(ROOT)),
                                     arm=arm, seed=seed, epochs=plan['epochs'], gpu=plan['gpus'][i%4], cpu=plan['fitCpus'][i%4]))
            save(out/'fit-jobs.json', jobs); progress(out/'progress.json', stage='fits', completed=0, total=8)
            fits = []
            # Fresh processes per wave: CUDA visibility is immutable after
            # initialization, so never reuse a fitted worker for another GPU.
            for wave in (jobs[:4],jobs[4:]):
                with ProcessPoolExecutor(max_workers=4, mp_context=ctx) as pool:
                    futures = [pool.submit(fit, j) for j in wave]
                    for future in as_completed(futures):
                        fits.append(future.result()); progress(out/'progress.json', stage='fits', completed=len(fits), total=8)
            fits.sort(key=lambda f:(f['arm'],f['seed'])); save(out/'fits.json', fits)
            progress(out/'progress.json', stage='locked-test-and-cpu-cost'); evaluate(ROOT, out, plan, fits)
            after = {p:sha(ROOT/p) for p in plan['hashes']}; save(out/'inputs-after.json', after); assert after == plan['hashes']
            save(out/'terminal.json', dict(completed=True, failed=False, provenancePassed=True, seconds=time.monotonic()-began,
                                          finishedAt=datetime.now(timezone.utc).isoformat()))
            progress(out/'progress.json', stage='complete')
    except BaseException as error:
        save(out/'failure.json', dict(error=repr(error), traceback=traceback.format_exc(), seconds=time.monotonic()-began)); raise


if __name__ == '__main__': main()
