"""Linux package identity, real-controller parity and two deployment games."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]
from benchmarks.compute_slot import compute_slot
from benchmarks.fogitos_v5_release.export import export
from benchmarks.fogitos_v4_release.study import unpack
from benchmarks.run_depth_eval import verify_files
from benchmarks.sketch5_parallel import hardware_gate, run_logged, save
from benchmarks.host_admission import HostAdmission
from benchmarks.misty_submission.bootstrap_checks import branch_checks


def read(path):
    return json.loads(Path(path).read_text())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = read(args.plan)
    assert plan['status'] == 'registered' and sys.platform == 'linux'
    out = ROOT/plan['output']
    out.mkdir(parents=True, exist_ok=False)
    state = dict(status='waiting for compute', attempts=[], strengthEvidence=False, uploaded=False)
    def record(**values):
        state.update(values, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out/'progress.json', state)
    record()
    try:
        with compute_slot(plan['id']) as fd:
            verify_files(plan)
            for name in plan['prerequisites']:
                assert read(ROOT/name)['passed'], name
            save(out/'protocol.json', plan)
            save(out/'hardware.json', hardware_gate())
            summary = export(plan, out/'fogitos-v5.zip')
            assert summary['sha256'] == plan['preparedArchiveSha256'], 'Local/Linux artifact differs'
            save(out/'export.json', summary)
            unpack(out/'fogitos-v5.zip', out/'relocated')
            root = out/'relocated'
            python = read(ROOT/plan['manifest'])['python']
            admission = HostAdmission(plan['hostAdmission'], [126,127,254,255], out/'host-admission')
            def run(label, command, timeout, timed=False):
                if timed:
                    record(status='waiting for host readiness', pending=label, active=None)
                    admission.wait(label)
                record(status='running', pending=None, active=label)
                attempt = dict(id=label, status='running')
                state['attempts'].append(attempt)
                result = run_logged(command, out/label, 0, timeout=timeout, slot_fd=fd)
                attempt.update(result, status='passed' if result['returncode']==0 else 'failed')
                record(active=None)
                assert result['returncode'] == 0 and result['peakProcessTreeRssBytes'] < 3*1024**3, label
                verify_files(plan)
            branches = branch_checks()
            assert len(branches) == 12
            save(out/'bootstrap.json', branches)
            run('regression', ['env', 'PYTHONPATH='+str(ROOT)+':'+str(root/'runtime/site-packages'),
                python, ROOT/'benchmarks/fogitos_v4_release/checks.py', '--root', root,
                '--source', root/'correctness/source/src', '--native', root/'correctness/native',
                '--stockfish', root/'runtime/stockfish', '--output', out/'regression/result.json'], 180)
            assert read(out/'regression/result.json')['passed']
            parity = []
            for index, seed in enumerate(plan['seeds']):
                rows = {}
                for arm in ('source', 'package'):
                    label = f'parity-{index}-{arm}'
                    build = root/'correctness' if arm=='package' else ROOT/plan['testedBuild']
                    cmd = [python, '-I', '-S', '-B', ROOT/'benchmarks/fogitos_v5_release/probe.py',
                        '--root', root if arm=='package' else ROOT, '--site', root/'runtime/site-packages',
                        '--build', build, '--stockfish', root/'runtime/stockfish',
                        '--case', ROOT/plan['cases'][index], '--correctness-plan',
                        root/'correctness-plan.json' if arm=='package' else ROOT/plan['testedRuntime'],
                        '--seed', seed, '--output', out/label/'result.json']
                    if arm=='package':
                        cmd.append('--package')
                    run(label, cmd, 180)
                    rows[arm] = read(out/label/'result.json')
                    assert rows[arm]['passed']
                for field in ('fingerprint', 'flags', 'nativeSha256', 'solverSha256'):
                    assert rows['source'][field] == rows['package'][field], field
                stderr = (out/f'parity-{index}-package/stderr.txt').read_text()
                assert 'FOWTRACE ' in stderr and 'logging_error' not in stderr
                parity.append(dict(seed=seed, matched=True))
                save(out/'parity.json', parity)
            games = []
            for color in ('white', 'black'):
                label = 'deployment-'+color
                run(label, [python, ROOT/'benchmarks/fogitos_v5_release/smoke.py',
                    '--plan', args.plan.resolve(), '--color', color, '--output', out/label/'game'], 3000, timed=True)
                result = read(out/label/'game/result.json')
                assert result['passed']
                games.append(result)
                save(out/'games.json', games)
            verify_files(plan)
            save(out/'gate.json', dict(passed=True, export=summary, parity=parity,
                bootstrapCases=12, deploymentGames=games, nativeRebuilt=False,
                strengthEvidence=False, arenaValidated=False, uploaded=False))
            record(status='completed; Linux package verified, arena validation pending')
    except BaseException as error:
        record(status='failed; preserve evidence', error=repr(error))
        raise


if __name__ == '__main__':
    main()
