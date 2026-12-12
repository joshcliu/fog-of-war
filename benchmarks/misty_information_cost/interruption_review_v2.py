"""Audit the stopped first game and exercise detached study supervision."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_information_cost.screen_v2 import schedule
from benchmarks.misty_information_cost.wire_requalification import commands
from benchmarks.misty_information_cost.wire_audit_v2 import audit_game


def read(path):
    return json.loads(Path(path).read_text())


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args(); plan = read(args.plan)
    with locked_job(args.plan) as job:
        target_path = ROOT/plan['targetProtocol']; target = read(target_path)
        base = ROOT/target['output']; spec = schedule(target)[0]
        folder = base/f"screen-{spec['seed']}-{spec['color']}"
        assert read(base/'protocol.json') == target
        for name, value in target['hashes'].items(): assert sha(ROOT/name) == value, name
        assert read(folder/'commands.json') == commands(target, spec, folder, target_path)
        replay = read(folder/'replay.json'); summary = read(folder/'summary.json')
        groups = [[json.loads(s) for s in (folder/(role+'.jsonl')).read_text().splitlines()]
                  for role in ('candidate', 'parent')]
        checked = audit_game(target, spec, replay, groups)
        assert summary['failure'] is None and summary['result'] == replay['result']
        points = .5 if replay['result'] == '1/2-1/2' else float(replay['result'] == '1-0')
        assert points == summary['score'] and summary['plies'] == len(replay['frames'])-1
        recorded = read(folder/'audit.json')
        # The shared checker defaults to diagnostic labeling; screen_v2 explicitly
        # labels full-length games as Mac strength observations. Preserve that label.
        assert checked['strengthEvidence'] is False and recorded['strengthEvidence'] is True
        checked['strengthEvidence'] = True
        assert all(recorded[k] == v for k,v in checked.items())
        assert recorded == read(folder/'result.json')
        # Actual launcher process exits before its child finishes. The supervisor
        # must publish completion and propagate a deliberately failing study.
        fixture = job.out/'fixture.py'
        fixture.write_text("import argparse,json,time\nfrom pathlib import Path\n"
            "p=argparse.ArgumentParser();p.add_argument('--plan');a=p.parse_args()\n"
            "d=json.loads(Path(a.plan).read_text());o=Path(d['output']);o.mkdir()\n"
            "time.sleep(2);(o/'finished.json').write_text(json.dumps({'finished':True}))\n"
            "raise SystemExit(d['fixtureExit'])\n")
        tests = []
        for code in (0,7):
            job_id = plan['id']+f'-exit{code}'
            child_plan = job.out/f'fixture-{code}.json'
            output = job.out/f'fixture-{code}-output'
            save(child_plan, dict(id=job_id, runner=str(fixture.relative_to(ROOT)),
                output=str(output.relative_to(ROOT)), wallSeconds=10, fixtureExit=code))
            command = [sys.executable, 'scripts/local_study_dispatch.py', '--plan', str(child_plan)]
            first = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=True)
            receipt = json.loads(first.stdout)
            status_path = Path(receipt['folder'])/'state.json'
            deadline = time.monotonic()+15
            while read(status_path)['status'] in ('dispatching','running') and time.monotonic()<deadline:
                time.sleep(.1)
            state = read(status_path)
            assert state['returncode'] == code and read(output/'finished.json')['finished']
            assert state['status'] == ('completed' if code == 0 else 'failed')
            duplicate = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
            assert duplicate.returncode != 0 and 'already exists' in duplicate.stderr
            tests.append(dict(exitCode=code, detachedCompleted=True, duplicateRefused=True,
                              supervisorPid=receipt['supervisorPid']))
        result = dict(passed=True, checkedAt=datetime.now(timezone.utc).isoformat(),
            completedGames=1, descriptivePoints=points, decisions=sum(checked['decisions']),
            emergencies=checked['emergencies'], firstGameAuditPassed=True,
            cohortCompleted=False, advancementAllowed=False,
            resourceSupervisionComplete=False, missingSupervisorReturnCode=True,
            interruptionCause='Supervisor absent after interrupted tool turn; exact termination signal unavailable.',
            newBotGames=0, launcherTests=tests,
            next='Preserve stopped cohort; any new screen requires fresh protocol/seeds and detached supervision.')
        save(job.out/'audit.json', result)
        job.record(auditPassed=True)


if __name__ == '__main__':
    main()
