"""Bounded deployment-policy checks, after the live opponent cohort terminates.

No engine work, games, global THP changes, container installation or upload.
"""
import argparse
import ast
from datetime import datetime, timezone
import errno
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from submission.misty_v1_compatible.thp_policy import configure, read_state


def branch_checks():
    checked = []

    def trial(name, states, setter_error=None, allow=True, expected_error=None):
        reads, sets = [], []
        def reader():
            index = len(reads)
            reads.append(index)
            value = states[index]
            if isinstance(value, Exception):
                raise value
            return value
        def setter():
            sets.append(1)
            if setter_error:
                raise setter_error
        try:
            result = configure(allow_unsupported=allow, reader=reader, setter=setter)
        except Exception as error:
            assert expected_error is not None and isinstance(error, expected_error), (name, error)
            result = None
        else:
            assert expected_error is None, name
        checked.append(dict(name=name, reads=len(reads), setters=len(sets), result=result))
        return checked[-1]

    row = trial('native-enable-to-disabled', [0, 1])
    assert row['setters'] == 1 and row['result']['disabled'] is True
    row = trial('inherited-disabled', [1, 1])
    assert row['setters'] == 0 and row['result']['finalState'] == 1
    row = trial('unsupported-explicit', [OSError(errno.EINVAL, 'unsupported')])
    assert row['reads'] == 1 and row['setters'] == 0
    assert row['result']['supported'] is False and row['result']['disabled'] is None
    trial('unsupported-strict', [OSError(errno.EINVAL, 'unsupported')], allow=False, expected_error=OSError)
    for code in (errno.EPERM, errno.ENOSYS, errno.EIO):
        trial('unexpected-query-error-'+str(code), [OSError(code, 'injected')], expected_error=OSError)
    for code in (errno.EINVAL, errno.EPERM):
        trial('setter-error-'+str(code), [0], setter_error=OSError(code, 'injected'), expected_error=OSError)
    trial('verification-failed', [0, 0], expected_error=RuntimeError)
    trial('unknown-state', [2], expected_error=RuntimeError)
    trial('verification-query-failed', [0, OSError(errno.EINVAL, 'injected')], expected_error=OSError)
    return checked


def flags(path):
    tree = ast.parse(path.read_text())
    assignment = next(n for n in tree.body if isinstance(n, ast.Assign)
                      and any(isinstance(t, ast.Name) and t.id == 'FLAGS' for t in n.targets))
    return list(ast.literal_eval(assignment.value))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    assert plan['status'] == 'registered' and sys.platform == 'linux'
    out = ROOT/plan['output']
    assert out.resolve().is_relative_to(ROOT/'results') and not out.exists()
    with compute_slot(plan['id']):
        verify_files(plan)
        state = json.loads((ROOT/'results/remote-jobs'/plan['afterJob']/'state.json').read_text())
        assert state['status'] in ('completed','failed')
        proc = Path('/proc')/str(state['pid'])/'cmdline'
        assert not proc.exists() or plan['afterJob'].encode() not in proc.read_bytes()
        out.mkdir(parents=True, exist_ok=False)
        report = dict(passed=False, engineWork=False, games=0, uploaded=False,
                      actualGvisorTested=False, packageRuntimeTested=False)
        try:
            identity = json.loads((ROOT/plan['frozenIdentity']).read_text())
            assert flags(ROOT/'submission/misty_v1/launch.py') == identity['flags']
            assert flags(ROOT/'submission/misty_v1_compatible/launch.py') == identity['flags']
            report['branchChecks'] = branch_checks()
            # Only this owned child sets its own policy; the runner and host
            # remain unchanged. The exec child independently reads inheritance.
            before = read_state()
            code = '''import json,runpy,subprocess,sys
p=sys.argv[1]
m=runpy.run_path(p)
result=m['configure'](allow_unsupported=False)
child=subprocess.check_output([sys.executable,'-I','-S','-B','-c',
    "import runpy,sys;print(runpy.run_path(sys.argv[1])['read_state']())",p],text=True,timeout=5)
print(json.dumps(dict(result=result,childState=int(child))))
'''
            run = subprocess.run([sys.executable,'-I','-S','-B','-c',code,
                                  str(ROOT/'submission/misty_v1_compatible/thp_policy.py')],
                                 capture_output=True, text=True, timeout=15, check=False)
            (out/'native-stdout.txt').write_text(run.stdout)
            (out/'native-stderr.txt').write_text(run.stderr)
            assert run.returncode == 0, run.stderr
            native = json.loads(run.stdout)
            assert native['result']['disabled'] is True and native['childState'] == 1
            assert read_state() == before
            verify_files(plan)
            report.update(passed=True, nativeInheritance=native,
                          runnerPolicyUnchanged=True, fixedFlagsMatch=True)
        except Exception as error:
            report['error'] = repr(error)
        report['createdAt'] = datetime.now(timezone.utc).isoformat()
        with (out/'summary.json').open('x') as handle:
            json.dump(report,handle,indent=2);handle.write('\n')
        print(json.dumps(report,indent=2))
        if not report['passed']:
            raise SystemExit(1)


if __name__ == '__main__':
    main()
