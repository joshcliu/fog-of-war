"""Separate full-length Mac screen of the already safety-tested composition.

Imports the tested wire path unchanged. Never combines timing or lazy-material
changes, promotes a default, or represents Mac scores as Linux validation.
"""
import argparse
import json
import os
from pathlib import Path
import platform
import sys
import time
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_lazy_material.local_screen import schedule, summarize, contracts
from benchmarks.misty_capacity_early.study import wire as safety_tested_wire


def read(path):
    return json.loads(Path(path).read_text())


def prerequisites(plan):
    screen = ROOT/plan['afterLocalScreen']
    assert read(screen/'progress.json')['status'] == 'completed'
    total = read(screen/'screen-summary.json')
    assert total['completedGames'] == 24 and not total['partial']
    assert total['cleanAudits'] and total['technicalFailures'] == total['forfeits'] == 0
    # A different hypothesis: its predecessor's score is not an admission gate.
    diagnostic = ROOT/plan['afterDiagnostic']
    assert read(diagnostic/'progress.json')['status'] == 'completed'
    assert read(diagnostic/'gate.json')['passed']
    for path in plan['prerequisites']:
        assert read(ROOT/path)['passed'], path


def verify_overlay(plan):
    for path, digest in read(ROOT/plan['overlayManifest'])['hashes'].items():
        assert sha(path) == digest, path


def play(plan, spec, out):
    started = time.monotonic()
    checked, error = None, None
    try:
        checked = safety_tested_wire(plan, spec, out)
        by_role = {}
        for role in ('candidate', 'parent'):
            rows = [json.loads(s) for s in (out/(role+'.jsonl')).read_text().splitlines()]
            assert rows
            for row in rows:
                assert 'lazyMaterial' not in row and 'timingProfile' not in row
                assert row['virtualBytes'] == 0 and len(row['roots']) <= 32
                assert row['currentWorlds'] <= 262144
            by_role[role] = dict(decisions=len(rows),
                emergencies=sum(r['source'] == 'emergency' for r in rows))
        assert checked['decisions'] == [by_role[r]['decisions'] for r in ('candidate', 'parent')]
        checked.update(byRole=by_role, sideByRole=dict(candidate=spec['color'],
            parent='black' if spec['color'] == 'white' else 'white'))
    except Exception as exc:
        error = repr(exc)
    finally:
        if (out/'replay.json').exists():
            replay = read(out/'replay.json')
            result = replay['result']
            score = (None if result == '*' else .5 if result == '1/2-1/2'
                else float(result == ('1-0' if spec['color'] == 'white' else '0-1')))
            summary = dict(seed=spec['seed'], color=spec['color'], stage=spec['stage'],
                result=result, score=score, reason=replay['reason'],
                failure=replay.get('failedSide'), plies=len(replay['frames'])-1,
                seconds=time.monotonic()-started, strengthEvidence=True,
                evidenceHost='macOS', linuxValidated=False)
            save(out/'summary.json', summary)
            save(out/'audit.json', {**(checked or {}), 'passed':error is None,
                'errors':[] if error is None else [error], 'summary':summary,
                'strengthEvidence':True, 'evidenceHost':'macOS', 'linuxValidated':False})
    if error is not None:
        raise AssertionError('Attempt preserved: '+error)
    return read(out/'audit.json')


def reporting_contracts(plan, out):
    """Exercise only the new reporting wrapper; never simulate chess here."""
    from unittest.mock import patch
    result = contracts(plan, out)
    cases = [('white', '1-0', None), ('black', '0-1', None),
             ('white', '1/2-1/2', None), ('black', '1-0', None),
             ('black', '*', 'wire-failure'), ('black', '0-1', 'mixed-feature'),
             ('black', '0-1', 'role-counts')]
    for index, (color, outcome, damage) in enumerate(cases):
        folder = out/f'wrapper-{index}'
        folder.mkdir()
        spec = dict(stage='screen', seed=index+1, color=color)
        counts = [3, 2] if color == 'white' else [2, 3]

        def fake_wire(_plan, _spec, target):
            save(target/'replay.json', dict(result=outcome, reason='synthetic reporting fixture',
                frames=[{} for _ in range(6)], failedSide='black' if damage == 'wire-failure' else None))
            if damage == 'wire-failure':
                raise AssertionError('Synthetic worker failure')
            for role, n in zip(('candidate', 'parent'), counts):
                row = dict(virtualBytes=0, roots=['synthetic'], currentWorlds=1, source='search')
                if role == 'candidate' and damage == 'mixed-feature':
                    row['timingProfile'] = {}
                (target/(role+'.jsonl')).write_text((json.dumps(row)+'\n')*n)
            return dict(passed=True, decisions=counts[::-1] if damage == 'role-counts' else counts,
                        candidateLargeTrees=1, strengthEvidence=False)

        with patch(__name__+'.safety_tested_wire', fake_wire):
            try:
                checked = play(plan, spec, folder)
            except AssertionError:
                assert damage is not None
                assert not read(folder/'audit.json')['passed']
                if damage == 'wire-failure':
                    assert read(folder/'summary.json')['score'] is None
            else:
                assert damage is None and checked['passed']
                expected = .5 if outcome == '1/2-1/2' else float(outcome == ('1-0' if color == 'white' else '0-1'))
                assert checked['summary']['score'] == expected
                assert checked['byRole']['candidate']['decisions'] == counts[0]
                assert checked['byRole']['parent']['decisions'] == counts[1]
                assert checked['sideByRole']['candidate'] == color
    result.update(reportingCases=len(cases), reportingSyntheticOnly=True)
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--index', type=int)
    p.add_argument('--output', type=Path)
    p.add_argument('--contracts', action='store_true')
    args = p.parse_args()
    plan = read(args.plan)
    specs = schedule(plan)
    if args.contracts:
        save(args.output/'result.json', reporting_contracts(plan, args.output))
        return
    if args.index is not None:
        save(args.output/'result.json', play(plan, specs[args.index], args.output))
        return
    assert sys.platform == 'darwin'
    with locked_job(args.plan) as job:
        prerequisites(plan)
        verify_overlay(plan)
        save(job.out/'host.json', dict(platform=platform.platform(),
            cpuCount=os.cpu_count(), load=os.getloadavg()))
        save(job.out/'candidate-identity.json', dict(protocolSha256=sha(args.plan),
            nativeModuleHashes=job.runtime['nativeModuleHashes'], sourcePins=plan['hashes'],
            overlayManifestSha256=sha(ROOT/plan['overlayManifest']),
            defaultChanged=False, linuxValidated=False))
        command = [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve()]
        folder = job.run('contracts', [*command, '--contracts', '--output', job.out/'contracts'], 60)
        assert read(folder/'result.json')['passed']
        for index, spec in enumerate(specs):
            verify_overlay(plan)
            label = f"screen-{spec['seed']}-{spec['color']}"
            job.record(activeGame=spec, hostLoadBeforeGame=os.getloadavg())
            try:
                job.run(label, [*command, '--index', index, '--output', job.out/label], spec['wallSeconds'])
            finally:
                total = summarize(job.out, specs, job.state['attempts'][1:])
                save(job.out/'screen-summary.json', total)
                job.record(completedGames=total['completedGames'], points=total['points'],
                    technicalFailures=total['technicalFailures'], activeGame=None)
            assert total['cleanAudits']
            print(json.dumps({k:total[k] for k in ('completedGames','points','wins','draws','losses','partial')}), flush=True)
        verify_overlay(plan)
        assert not total['partial']
        activated = sum(g['audit']['candidateLargeTrees'] for g in total['games'])
        save(job.out/'gate.json', dict(passed=total['passed'] and activated > 0,
            summary=total, candidateLargeTreeDecisions=activated,
            protocolSha256=sha(args.plan), sourcePins=len(plan['hashes']),
            completedAt=datetime.now(timezone.utc).isoformat(), strengthEvidence=True,
            evidenceHost='macOS', linuxValidated=False, goalComplete=False,
            promotion=False, confirmation=False,
            next='Separate Linux preflight and fresh Linux validation; no automatic promotion.'))


if __name__ == '__main__':
    main()
