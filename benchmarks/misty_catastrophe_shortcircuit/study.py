"""Linux release parity, sequential safety and one isolated strength screen."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]
from benchmarks.compute_slot import compute_slot
from benchmarks.host_admission import HostAdmission
from benchmarks.run_depth_eval import verify_files
from benchmarks.sketch5_parallel import hardware_gate, run_logged, save
from benchmarks.misty_catastrophe_shortcircuit.release import extract


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args(); plan = read(args.plan)
    assert plan['status'] == 'registered', 'Draft protocols cannot launch'
    out = ROOT/plan['output']; out.mkdir(parents=True, exist_ok=False)
    state = dict(status='waiting for compute', attempts=[], stages={}, selected=None)

    def record(**kwargs):
        state.update(kwargs, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out/'progress.json', state)

    record()
    try:
        with compute_slot(plan['id']) as fd:
            verify_files(plan); save(out/'protocol.json', plan)
            for name in plan['expectedFilesSha256']:
                if name.startswith('benchmarks/'):
                    target = out/'source-snapshot'/name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(ROOT/name, target)
            for path in plan['prerequisites']:
                assert read(ROOT/path)['passed'], path
            save(out/'hardware.json', hardware_gate())
            pins = extract(plan)
            save(out/'manifest.json', dict(hashes=pins, changedSourceFiles=[],
                change='Opt-in instance-local guard callable in adapter', defaultEnabled=False))
            runtime = dict(arms=dict(combined=dict(build=plan['build']+'/parent', combined=True)))
            save(out/'runtime.json', runtime)
            manifest = read(ROOT/plan['manifest']); python = Path(manifest['python'])
            admission = HostAdmission(plan['hostAdmission'], [126,127,254,255], out/'host-admission')

            def verify():
                verify_files(plan)
                for path, digest in pins.items():
                    assert sha(ROOT/path) == digest, path

            def run(label, cmd, timeout):
                verify()
                record(status='waiting for host readiness', active=None, pending=label)
                admission.wait(label)
                record(status='running', active=label, pending=None)
                attempt = dict(id=label, status='running')
                state['attempts'].append(attempt); record()
                try:
                    result = run_logged(cmd, out/label, 0, timeout=timeout, slot_fd=fd)
                except BaseException as exc:
                    attempt.update(status='failed', error=repr(exc)); record(active=None)
                    raise
                attempt.update(result, status='completed' if result['returncode'] == 0 else 'failed')
                record(active=None)
                verify()
                return result

            launch = [python, ROOT/'benchmarks/misty_thp/launch.py', '--mode', 'off', '--', python]
            results = []
            for index, spec in enumerate(plan['cases']):
                arms = ('parent','off','on') if spec['iterations'] is not None else (
                    ('parent','on') if index % 2 == 0 else ('on','parent'))
                group = []
                for arm in arms:
                    label = f'controller-{index}-{arm}'
                    result = run(label, [*launch, ROOT/'benchmarks/misty_catastrophe_shortcircuit/combined_probe.py',
                        '--plan', args.plan.resolve(), '--arm', arm, '--index', index,
                        '--output', out/label/'result.json'], plan['probeSeconds'])
                    assert result['returncode'] == 0 and result['peakProcessTreeRssBytes'] < 6*1024**3, label
                    probe = read(out/label/'result.json'); assert probe['passed']; group.append(probe)
                assert all(p['before'] == group[0]['before'] for p in group)
                assert all(p['fingerprint']['roots'] == group[0]['fingerprint']['roots'] for p in group)
                if spec['iterations'] is not None:
                    assert all(p['fingerprint'] == group[0]['fingerprint'] for p in group)
                results.append(dict(index=index, arms=list(arms),
                    seconds=[p['decision']['decisionSeconds'] for p in group]))
            save(out/'preflight.json', dict(passed=True, cases=results, strengthEvidence=False))

            game_plan = dict(manifest=plan['manifest'], opponents=['parent'],
                smoke=plan['smoke'], screen=plan['screen'], bots={})
            for name in ('candidate','parent'):
                game_plan['bots'][name] = dict(kind='bounded-misty',
                    label='Combined EP '+('catastrophe shortcut' if name == 'candidate' else 'parent'),
                    adapter='benchmarks/misty_catastrophe_shortcircuit/combined_adapter.py',
                    flags=(['--catastrophe-shortcircuit'] if name == 'candidate' else [])+[
                        '--seed-once','--correctness-plan',str((out/'runtime.json').relative_to(ROOT)),
                        '--correctness-arm','combined',*plan['baseFlags']])
            save(out/'game-plan.json', game_plan)
            games = []
            for phase, count, seed_start in (('smoke',8,plan['safetySeed']),('screen',24,plan['screenSeed'])):
                summary = dict(games=0, expectedGames=count, points=0, failures=0, partial=True)
                state['stages'][phase] = summary; stage_games = []
                for pair in range(count//2):
                    for color in ('white','black'):
                        seed = seed_start+pair; label = f'{phase}-{seed}-{color}'
                        folder = out/label/'game'
                        result = run(label, [*launch, ROOT/'benchmarks/misty_seed_once/match.py',
                            '--plan', out/'game-plan.json', '--opponent','parent','--stage',phase,
                            '--seed',seed,'--color',color,'--output',folder], plan['gameSeconds'])
                        # Preserve played-game failures in the score ledger before
                        # stopping. A missing summary remains a failed attempt,
                        # never an unplayed game eligible for a silent rerun.
                        if (folder/'summary.json').exists():
                            game = read(folder/'summary.json')['games'][0]
                            entry = {k:v for k,v in game.items() if k != 'metrics'}
                            games.append(entry); stage_games.append(entry); save(out/'games.json', games)
                            summary.update(games=len(stage_games),
                                points=sum(g['score'] or 0 for g in stage_games),
                                wins=sum(g['score'] == 1 for g in stage_games),
                                draws=sum(g['score'] == .5 for g in stage_games),
                                losses=sum(g['score'] == 0 for g in stage_games),
                                failures=sum(bool(g['failure']) or g['score'] is None for g in stage_games),
                                partial=len(stage_games) < count)
                            record()
                        else:
                            summary['unreportedAttempts'] = summary.get('unreportedAttempts',0)+1; record()
                            raise RuntimeError('Game attempt has no closed summary: '+label)
                        assert result['returncode'] == 0 and result['peakProcessTreeRssBytes'] < 6*1024**3, label
                        assert read(folder/'audit.json')['passed'] and not game['failure'] and game['score'] is not None
                        metrics_paths = list(folder.glob('*metrics.jsonl'))
                        assert len(metrics_paths) == 2, 'Expected both private decision streams'
                        for path in metrics_paths:
                            rows = [json.loads(line) for line in path.read_text().splitlines()]
                            enabled = '-opponent-metrics' not in path.name
                            assert rows and all(bool(r.get('catastropheShortcircuit',{}).get('enabled')) == enabled for r in rows)
                assert summary['games'] == count and summary['failures'] == 0
            verify(); passed = state['stages']['screen']['points'] >= 15
            save(out/'gate.json', dict(passed=passed, completed=True, stages=state['stages'],
                selection='eligible for separately registered confirmation' if passed else 'below advancement',
                defaultChanged=False, uploaded=False, confirmationLaunched=False,
                goalAchieved=False, goalReason='Frozen incumbent and other-opponent fresh tests still required'))
            record(status='completed; candidate not promoted', selected='catastrophe-shortcircuit' if passed else None)
    except BaseException as exc:
        record(status='failed; preserve evidence and stop', error=repr(exc), active=None)
        raise


if __name__ == '__main__':
    main()
