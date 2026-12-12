"""Fresh confirmation of the unchanged, independently reviewed recovery policy."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from benchmarks.suffix_witness.controller_study import read, sha, save


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = read(args.plan)
    from benchmarks.compute_slot import compute_slot
    from benchmarks.continual_search.resources import hardware
    from benchmarks.misty_issue_combination.parallel_remainder import schedule
    from benchmarks.continual_search.startup_admission import audit as startup_audit
    import benchmarks.guard_monotonic_games.run as parallel
    assert plan['status'] == 'registered'
    started = time.monotonic()
    with compute_slot(plan['id']) as lock_fd:
        output = ROOT / plan['output']
        output.mkdir(exist_ok=False)
        save(output / 'protocol.json', plan)
        prerequisite = read(ROOT / plan['screenReview'])
        assert prerequisite['passed'] and prerequisite['advanced']
        assert prerequisite['results']['games'] == 24 and prerequisite['results']['forfeits'] == 0
        assert prerequisite['results']['points'] >= 15
        screen_plan = read(ROOT / plan['screenPlan'])
        for path in plan['unchangedPolicyFiles']:
            assert plan['hashes'][path] == screen_plan['hashes'][path]
        assert plan['remoteHashes'] == screen_plan['remoteHashes']
        assert plan['qualifiedNativeSha256'] == screen_plan['qualifiedNativeSha256']
        pins = {**plan['hashes'], **plan['remoteHashes']}
        package_root = ROOT / plan['opponent']['root']
        package = read(package_root / 'package-manifest.json')
        assert sha(package_root / 'package-manifest.json') == plan['opponent']['manifestSha256']
        for path, item in package['files'].items():
            file = package_root / path
            assert file.resolve().is_relative_to(package_root.resolve()) and file.stat().st_size == item['bytes']
            pins[str(file.relative_to(ROOT))] = item['sha256']
        python = ROOT / plan['python']
        pins[str(python.resolve().relative_to(ROOT))] = sha(python.resolve())
        def verify():
            values = {path: sha(ROOT / path) for path in pins}
            assert values == pins, 'Source or binary changed'
            return values
        save(output / 'inputs-before.json', verify())
        save(output / 'frozen-manifest.json', dict(hashes=pins, protocolSha256=sha(args.plan),
             qualifiedNativeSha256=plan['qualifiedNativeSha256'], defaultChanged=False))
        resources = hardware(plan['resources'], plan['resources']['maximumWorkers'])
        save(output / 'hardware.json', resources)
        parallel.LANES = resources['lanes']
        os.sched_setaffinity(0, {cpu for lane in resources['lanes'] for cpu in lane})
        slots = output / 'startup-slots'
        slots.mkdir(exist_ok=False)
        for index in range(plan['resources']['startupSlots']):
            (slots / str(index)).touch(exist_ok=False)
        attempts, games = [], []
        failed = False
        def progress(status):
            parallel.save(output / 'progress.json', dict(status=status, attempts=attempts, games=games,
                checkedAt=datetime.now(timezone.utc).isoformat(), partial=status != 'completed',
                workers=len(resources['lanes'])))
        try:
            def run(index, lane):
                assert time.monotonic() - started < plan['wallSeconds'] - plan['maxGameSeconds']
                spec = plan['confirmation'][index]
                folder = output / spec['id']
                command = [python, ROOT / 'benchmarks/suffix_witness/controller_match.py', '--plan',
                    args.plan.resolve(), '--stage', 'confirmation', '--index', str(index), '--output', folder / 'game']
                execution = parallel.run_logged(command, folder, lane, timeout=plan['maxGameSeconds'], slot_fd=lock_fd)
                assert execution['returncode'] == 0, spec['id'] + ' failed; preserve outcome'
                assert execution['peakProcessTreeRssBytes'] < plan['resources']['rssGateGiB'] * 1024**3
                assert read(folder / 'game/audit.json')['passed']
                return dict(index=index, id=spec['id'], stage='confirmation', lane=lane, ok=True)
            def publish(row):
                attempts.append(row)
                index = row.get('index', row.get('spec'))
                path = output / plan['confirmation'][index]['id'] / 'game/summary.json'
                if path.exists():
                    games.append(read(path))
                progress('running confirmation')
            progress('starting confirmation')
            rows = schedule(list(range(100)), resources['lanes'], run, publish)
            assert len(rows) == 100 and all(row['ok'] for row in rows), 'Stopped for review; no rerolls'
            startup = startup_audit(sorted(output.glob('*/game/startup-admission.jsonl')), plan['resources']['startupSlots'])
            assert startup['initializations'] == 200
            save(output / 'startup-admission-audit.json', startup)
            assert len(games) == 100 and sum(game['white'] for game in games) == 50
            assert not any(game['failure'] for game in games)
            pairs = defaultdict(list)
            for game in games:
                pairs[game['seed']].append(game['score'])
            assert len(pairs) == 50 and all(len(values) == 2 for values in pairs.values())
            pair_scores = [sum(values)/2 for _, values in sorted(pairs.items())]
            rng = random.Random(plan['bootstrapSeed'])
            bootstrap = sorted(sum(rng.choices(pair_scores, k=50))/50 for _ in range(20000))
            interval = [bootstrap[499], bootstrap[19499]]
            points = sum(game['score'] for game in games)
            passed = points >= 60 and interval[0] > .5
            save(output / 'gate.json', dict(completed=True, clean=True, passed=passed,
                games=100, points=points, wins=sum(g['score']==1 for g in games),
                draws=sum(g['score']==.5 for g in games), losses=sum(g['score']==0 for g in games),
                forfeits=0, pairedBootstrap95=interval, independentReplicationRequired=True,
                otherOpponentChecksRequired=True, defaultChanged=False, arenaUpload=False))
            progress('completed')
        except BaseException as error:
            failed = True
            save(output / 'failure.json', dict(error=repr(error)))
            progress('failed; preserve results, no rerun')
            raise
        finally:
            save(output / 'inputs-after.json', verify())
            save(output / 'terminal.json', dict(failed=failed, completedAt=datetime.now(timezone.utc).isoformat(),
                                              seconds=time.monotonic()-started, defaultChanged=False))


if __name__ == '__main__':
    main()
