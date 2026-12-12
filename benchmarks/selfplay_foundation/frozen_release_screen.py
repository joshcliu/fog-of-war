"""Completed recurrent checkpoint versus the immutable Fogitos v5 release."""
import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import resource
import subprocess
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import referee
from benchmarks.host_admission import HostAdmission
from benchmarks.misty_rules_baselines.turn_isolation import isolated_bot
from benchmarks.selfplay_foundation.audit_wire import audit_game, contracts


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n'); temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args(); plan = read(args.plan)
    assert plan['status'] == 'registered' and os.uname().nodename == 'sketch5.csail.mit.edu'
    assert sorted(os.sched_getaffinity(0)) == plan['resources']['cpuAffinity']
    assert os.environ.get('CUDA_VISIBLE_DEVICES') == '' and os.environ.get('FOW_GPU_PILOT') != '1'
    for filename in ('.source-slot.lock', '.compute-slot.lock'):
        with (ROOT / 'results' / filename).open('a+') as file:
            try: fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError: pass
            else: raise RuntimeError('Missing parent lock')
    assert resource.getrlimit(resource.RLIMIT_AS)[0] == plan['resources']['parentAddressSpaceGiB'] * 1024**3
    out = ROOT / plan['output']; out.mkdir(exist_ok=False)
    save(out / 'protocol.json', plan)
    progress = dict(status='preflight', games=[], attempts=[], active=None, defaultChanged=False)
    started = time.monotonic()

    def record(status):
        progress.update(status=status, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out / 'progress.json', progress)

    def verify():
        for path, digest in {**plan['hashes'], **plan['remoteArtifacts']}.items():
            if sha(ROOT / path) != digest: raise ValueError('Changed input: ' + path)
        if time.monotonic() - started >= plan['wallSeconds']: raise TimeoutError('Study wall guard')

    def expired(signum, frame):
        raise TimeoutError('Registered per-game wall guard expired')

    signal.signal(signal.SIGALRM, expired)
    record('preflight')
    try:
        verify()
        wire = read(ROOT / plan['wireReview']); assert wire['passed'] and wire['failures'] == 0
        assert wire['modelSha256'] == plan['modelSha256']
        learning = read(ROOT / plan['trainingReview'])
        complete = next(r for r in learning['runs'] if r['id'] == 'seed1-current')
        assert learning['passed'] and complete['targetReached'] and complete['final']['sha256'] == plan['modelSha256']
        release = read(ROOT / plan['opponent']['releaseReview'])
        assert release['passed'] and release['archiveSha256'] == plan['opponent']['archiveSha256']
        package_root = ROOT / plan['opponent']['root']
        package = read(package_root / 'package-manifest.json')
        def verify_package():
            for name, item in package['files'].items():
                path = package_root / name
                assert path.resolve().is_relative_to(package_root.resolve()) and path.is_file()
                assert path.stat().st_size == item['bytes'] and sha(path) == item['sha256'], name
        verify_package()
        info = subprocess.check_output([str(ROOT / plan['opponent']['python']), '-I', '-S', '-B', '-c',
            'import sys,json;print(json.dumps(dict(version=list(sys.version_info[:3]),executable=sys.executable)))'], text=True)
        interpreter = json.loads(info); assert interpreter['version'][:2] == [3,14]
        interpreter['sha256'] = sha(Path(interpreter['executable']).resolve())
        save(out / 'opponent-runtime.json', interpreter)
        freeze = subprocess.check_output([str(ROOT / '.tools/bin/uv'), 'pip', 'freeze', '--python', sys.executable], text=True)
        assert hashlib.sha256(freeze.encode()).hexdigest() == plan['runtimeFreezeSha256']
        (out / 'environment.txt').write_text(freeze)
        fixture = ROOT / plan['auditFixture']
        save(out / 'audit-contracts.json', contracts(read(fixture / 'replay.json'), True,
            plan['modelSha256'], read(fixture / 'isolation.json')))
        admission = HostAdmission(plan['hostAdmission'], plan['resources']['cpuAffinity'], out / 'host-admission')
        for spec in plan['games']:
            verify(); progress['active'] = spec['id']; record('waiting for host readiness')
            admission.wait(spec['id']); verify()
            attempt = dict(**spec, status='started'); progress['attempts'].append(attempt)
            folder = out / spec['id']; folder.mkdir(); record('playing')
            candidate = [sys.executable, '-u', '-m', 'research.selfplay.bot', '--model',
                str(ROOT / plan['model']), '--seed', str(spec['seed'] * 2)]
            metrics = folder / 'opponent-metrics.jsonl'
            opponent = [str(ROOT / plan['opponent']['python']), '-I', '-S', '-B',
                str(package_root / 'launch.py'), '--seed', str(spec['seed'] * 2 + 1), '--metrics', str(metrics)]
            commands = [candidate, opponent] if spec['white'] else [opponent, candidate]
            save(folder / 'commands.json', commands)
            isolation = []; begin = time.monotonic()
            signal.alarm(min(plan['maxGameSeconds'], max(1, int(plan['wallSeconds'] - (begin - started)))))
            try:
                with patch.object(referee, 'Bot', isolated_bot(referee.Bot, isolation)):
                    replay = referee.run_match(*commands, base=plan['baseSeconds'], increment=plan['incrementSeconds'], max_plies=1000,
                        match_id=spec['id'], white_name='Recurrent PPO continued control' if spec['white'] else 'Frozen Fogitos v5 package',
                        black_name='Frozen Fogitos v5 package' if spec['white'] else 'Recurrent PPO continued control')
            finally:
                signal.alarm(0); save(folder / 'isolation.json', isolation)
            save(folder / 'replay.json', replay)
            result = replay['result']
            score = None if result == '*' else .5 if result == '1/2-1/2' else float(result == ('1-0' if spec['white'] else '0-1'))
            row = dict(**spec, result=result, reason=replay['reason'], score=score,
                failure=replay.get('failedSide'), seconds=time.monotonic() - begin,
                plies=len(replay['frames']) - 1)
            progress['games'].append(row); record('auditing closed game')
            # Every result is recorded before a failure aborts the cohort.
            audit = audit_game(replay, spec['white'], plan['modelSha256'], isolation,
                memory_gib=plan['resources']['sampledRssGateGiB'])
            opponent_rows = [json.loads(line) for line in metrics.read_text().splitlines() if line.strip()]
            opponent_plies = list(range(1 if spec['white'] else 0, row['plies'], 2))
            assert len(opponent_rows) == len(opponent_plies), 'Incomplete opponent metrics'
            assert [r['move'] for r in opponent_rows] == [replay['frames'][p + 1]['move'] for p in opponent_plies]
            assert [r['ply'] for r in opponent_rows] == opponent_plies
            assert all(abs(r['inputClockSeconds'] - replay['frames'][p]['clocks'][0 if not spec['white'] else 1]) <= 2e-6
                       for r,p in zip(opponent_rows,opponent_plies))
            row.update(auditPassed=True, opponentDecisionSources=dict(__import__('collections').Counter(
                r['source'] for r in opponent_rows)), opponentEmptyBeliefDecisions=sum(r['currentWorlds'] == 0 for r in opponent_rows))
            save(folder / 'audit.json', audit); verify()
            attempt['status'] = 'completed'; progress['active'] = None; record('closed')
        verify_package()
        assert sha(Path(interpreter['executable']).resolve()) == interpreter['sha256']
        assert len(progress['games']) == 24 and len(progress['attempts']) == 24
        points = sum(row['score'] for row in progress['games'])
        pairs = [(progress['games'][i]['score'] + progress['games'][i + 1]['score']) / 2 for i in range(0, 24, 2)]
        save(out / 'gate.json', dict(completed=True, clean=True, games=24, points=points,
            pairedPoints=pairs, advanced=points >= 15, failures=0, modelSha256=plan['modelSha256'],
            opponentPackageSha256=plan['opponent']['manifestSha256'], confirmationLaunched=False, defaultChanged=False, arenaUpload=False))
        record('completed; fixed screen only, no promotion')
    except BaseException as error:
        if progress['attempts'] and progress['attempts'][-1]['status'] == 'started':
            progress['attempts'][-1].update(status='failed', error=repr(error))
        progress['error'] = repr(error); record('failed; preserve all attempts and stop')
        save(out / 'gate.json', dict(completed=False, clean=False, advanced=False,
            games=len(progress['games']), error=repr(error), defaultChanged=False))
        raise


if __name__ == '__main__': main()
