"""Preregistered B/R/S/RS validity study; does not launch strength games."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate, run_logged, save, sha
from benchmarks.misty_search_factorial.commands import ARMS


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    a = p.parse_args()
    plan = json.loads(a.plan.read_text())
    assert plan['status'] == 'registered' and plan['gamesAuthorized'] is False
    out = ROOT / plan['output']
    out.mkdir(parents=True, exist_ok=False)
    state = dict(status='waiting', fixed={}, deadlines={}, wire={}, private=[],
                 strengthEvidence=False, gamesAuthorized=False)

    def checkpoint(**kw):
        state.update(kw, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out / 'progress.json', state)

    checkpoint()
    try:
        with compute_slot(plan['id']) as slot:
            end = time.monotonic() + plan['wallSeconds']
            verify_files(plan)
            manifests = {}
            paths = {}
            for label in ('parent', 'refinement'):
                paths[label] = ROOT / plan[label + 'Manifest']
                assert sha(paths[label]) == plan[label + 'ManifestSha256']
                manifests[label] = json.loads(paths[label].read_text())
                verify_files(manifests[label])
            parent = manifests['parent']
            assert parent['python'] == manifests['refinement']['python']
            assert parent['stockfish'] == manifests['refinement']['stockfish']
            thp = json.loads((ROOT / plan['thpGate']).read_text())
            assert thp['passed']
            save(out / 'protocol.json', plan)
            save(out / 'hardware.json', hardware_gate())
            save(out / 'provenance.json', dict(protocolSha256=sha(a.plan),
                 parentManifestSha256=sha(paths['parent']),
                 refinementManifestSha256=sha(paths['refinement'])))

            def run(name, script, flags):
                checkpoint(active=name)
                remaining = end - time.monotonic()
                assert remaining > 0, 'Whole-study time limit'
                result_dir = out / 'reports' / name
                args = [parent['python'], ROOT / 'benchmarks/misty_search_factorial' / script,
                        '--parent', paths['parent'], '--refinement', paths['refinement'],
                        '--output', result_dir, *flags]
                # Applied once per process tree; inherited by owned engines.
                cmd = [parent['python'], ROOT / 'benchmarks/misty_thp/launch.py',
                       '--mode', 'off', '--', *args]
                result = run_logged(cmd, out / 'processes' / name, 0,
                    timeout=min(plan['perCaseSeconds'], remaining), slot_fd=slot)
                assert result['returncode'] == 0, name + ' failed; preserve and review'
                assert result['peakProcessTreeRssBytes'] < 6 * 1024**3
                return json.loads((result_dir / 'report.json').read_text())

            checkpoint(status='disabled CLI contract')
            state['commandContract'] = run('commands', 'command_contract.py', [])
            assert state['commandContract']['passed']
            for fixture in plan['fixedFixtures']:
                rows = {}
                checkpoint(status='fixed-work ' + fixture['name'])
                for arm in fixture['arms']:
                    flags = ['--arm', arm, '--case', ROOT / fixture['case'],
                             '--seed', fixture['seed'], '--iterations', fixture['iterations']]
                    if fixture.get('capacityFixture'):
                        flags.append('--capacity-fixture')
                    rows[arm] = run(f"fixed-{fixture['name']}-{arm}", 'probe.py', flags)
                    parameters = rows[arm]['parameters']
                    assert parameters['i_sample_size'] == 32 and parameters['use_rust_tree'] is True
                    if fixture.get('capacityFixture'):
                        assert parameters['kluss_k'] is None and parameters['max_actions'] == 0
                        assert parameters['use_rust_eq'] is False
                        assert rows[arm]['capacityFixture'] and rows[arm]['explicitLegalMoveMask']
                    else:
                        assert parameters['kluss_k'] == 2 and parameters['max_actions'] == 1
                        assert not rows[arm]['capacityFixture'] and rows[arm]['explicitLegalMoveMask'] is None
                state['fixed'][fixture['name']] = rows
                checkpoint()
                if fixture['name'] == 'below-cap':
                    assert rows['B']['result'] == rows['R']['result'], 'Refinement changes pre-cap policy'
                    assert not any(r['interrupted'] for r in rows.values())
                elif fixture['name'] == 'capacity':
                    b, r = rows['B'], rows['R']
                    assert b['trace']['capacityExceptions'] and b['interrupted']
                    assert r['trace']['frozen'] and not r['trace']['capacityExceptions'] and not r['interrupted']
                    assert r['result']['solution']['iterations'] == fixture['iterations']
                    assert r['result']['solution']['iterations'] > b['result']['solution']['iterations']
                    boundary = r['trace']['frozenAfterCheckpoint']
                    prefixes = [{s['iterations']: s['policyDigest'] for s in row['trace']['snapshots']
                                 if s['iterations'] <= boundary} for row in (b, r)]
                    assert prefixes[0] and prefixes[0] == prefixes[1]
                elif fixture['name'] == 'selection':
                    for off, on in (('B', 'S'), ('R', 'RS')):
                        assert rows[off]['result']['roots'] == rows[on]['result']['roots']
                        assert rows[on]['result']['solution']['treeNodes'] > rows[off]['result']['solution']['treeNodes']
                        assert rows[on]['result']['riskCounts'] == rows[off]['result']['riskCounts']

            checkpoint(status='completed policies on cancellation')
            for i, arm in enumerate(ARMS):
                r = run('deadline-' + arm, 'probe.py', ['--arm', arm,
                    '--case', ROOT / plan['deadlineCase'], '--seed', plan['deadlineSeed'] + i,
                    '--iterations', 4096, '--force-deadline'])
                assert r['interrupted'] and r['forcedCheckpoint'] == r['result']['solution']
                state['deadlines'][arm] = r
                checkpoint()

            checkpoint(status='production command validation')
            for i, arm in enumerate((*ARMS, 'disabled')):
                flags = ['--arm', 'B' if arm == 'disabled' else arm, '--seed', plan['wireSeed'] + i]
                if arm == 'disabled':
                    flags += ['--disabled-wrapper']
                r = run('wire-' + arm, 'wire_probe.py', flags)
                assert r['passed']
                state['wire'][arm] = r
                checkpoint()

            checkpoint(status='held-out private-history contracts')
            for i, case in enumerate(plan['privateCases']):
                rows = {}
                order = ARMS[i % 4:] + ARMS[:i % 4]
                for arm in order:
                    rows[arm] = run(f'private-{i}-{arm}', 'probe.py', ['--arm', arm,
                        '--case', ROOT / case['case'], '--seed', plan['privateSeed'] + i, '--private'])
                    assert rows[arm]['decisions'] == case['decisions']
                state['private'].append(dict(case=case['case'], order=order, summaries=rows))
                checkpoint()
                for arm in ARMS[1:]:
                    assert rows[arm]['emergencies'] <= rows['B']['emergencies'], 'Extra emergency decisions'
            verify_files(plan)
            for manifest in manifests.values():
                verify_files(manifest)
            save(out / 'gate.json', dict(passed=True, arms=list(ARMS),
                decisionsPerArm=sum(c['decisions'] for c in plan['privateCases']),
                commandContract=True, refinementMechanism=True, selectionMechanism=True,
                retainedPolicies=True, privateContracts=True, strengthEvidence=False,
                gamesAuthorized=False))
            checkpoint(status='complete; separate safety and strength protocol required', active=None)
    except BaseException as error:
        checkpoint(status='stopped; review required', error=repr(error))
        raise


if __name__ == '__main__':
    main()
