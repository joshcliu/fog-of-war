"""Conditional, unchanged-candidate qualification against the full goal roster."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]
from benchmarks.compute_slot import compute_slot
from benchmarks.host_admission import HostAdmission
from benchmarks.run_depth_eval import verify_files
from benchmarks.sketch5_parallel import hardware_gate, run_logged, save, sha
from benchmarks.misty_validation.contracts import OPPONENTS, schedule, summarize, all_opponents_pass
from benchmarks.misty_goal_roster import opponents


def read(path):
    return json.loads(Path(path).read_text())


def prerequisites(plan, verify=verify_files, verify_opponents=opponents.verify):
    """Reject substitutions and partial screens before consuming any new seeds."""
    roster = read(ROOT/plan['roster'])
    assert list(plan['opponents']) == list(OPPONENTS)
    for spec in roster['opponents']:
        assert plan['bots'][spec['id']] == spec
    verify_opponents(plan, roster['localProvenanceAudit']['filesSha256'])
    target = read(ROOT/plan['selectionProtocol'])
    base = ROOT/target['output']
    gate = read(base/'gate.json'); progress = read(base/'progress.json')
    review = read(ROOT/plan['selectionReview'])
    assert gate['completed'] and gate['passed']
    assert progress['status'] == 'completed; candidate not promoted'
    assert progress['active'] is None and progress['selected'] == 'catastrophe-shortcircuit'
    stage = gate['stages']['screen']
    assert stage['games'] == stage['expectedGames'] == 24 and not stage['partial']
    assert stage['points'] >= 15 and stage['failures'] == 0
    assert review['passed'] and review['advanced'] and review['actualRuntimeHashesVerified']
    assert review['scores'] == gate['stages']
    assert read(base/'game-plan.json')['bots']['candidate'] == plan['bots']['candidate']
    assert read(ROOT/plan['harnessGate'])['passed']
    verify(target)
    verify(dict(expectedFilesSha256=read(base/'manifest.json')['hashes']))
    manifest = read(ROOT/plan['manifest']); verify(manifest)
    verify(dict(expectedFilesSha256=plan['frozenOpponentFiles']))
    for spec in roster['opponents']:
        if 'identity' in spec:
            assert sha(ROOT/spec['identity']) == spec['identitySha256']
            identity = read(ROOT/spec['identity'])
            if spec['kind'] == 'bounded-misty':
                assert identity['flags'] == spec['flags']
                verify_opponents(plan, identity.get('candidateFiles', {}))
        if spec['kind'] == 'bounded-misty':
            verify_opponents(plan, {spec['adapter']:spec['adapterSha256']})
            assert sha(ROOT/spec['runtimeManifest']) == spec['runtimeManifestSha256']
        else:
            assert sha(ROOT/spec['binary']) == spec['binarySha256']
    return dict(selectionPoints=stage['points'], selectionReviewSha256=sha(ROOT/plan['selectionReview']),
        candidate=plan['bots']['candidate'], candidateRuntime=read(base/'manifest.json'),
        opponents={s['id']:s for s in roster['opponents']},
        manifestSha256=sha(ROOT/plan['manifest']), candidateChanged=False)


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    args = p.parse_args(); plan = read(args.plan)
    assert plan['status'] == 'registered'
    out = ROOT/plan['output']; out.mkdir(parents=True, exist_ok=False)
    state = dict(status='waiting for compute', attempts=[], stages={}, active=None,
                 goalAchieved=False, defaultChanged=False, confirmationLaunched=False)
    def record(**kw):
        state.update(kw, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out/'progress.json', state)
    record()
    try:
        with compute_slot(plan['id']) as fd:
            verify_files(plan); save(out/'protocol.json', plan)
            # The closed selection gate is checked before restoring anything.
            selected = read(ROOT/plan['selectionReview'])
            assert selected['passed'] and selected['advanced']
            opponents.prepare(plan)
            identity = prerequisites(plan); save(out/'identity.json', identity)
            save(out/'hardware.json', hardware_gate())
            for name in plan['expectedFilesSha256']:
                if name.startswith('benchmarks/'):
                    dest = out/'source-snapshot'/name; dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(ROOT/name, dest)
            runtime = read(ROOT/plan['manifest'])
            admission = HostAdmission(plan['hostAdmission'], plan['resources']['cpuAffinity'], out/'host-admission')
            for phase in ('safety-short', 'safety-normal', 'screen'):
                expected = schedule(plan, phase)
                games = {n:[] for n in OPPONENTS}; audits = {n:[] for n in OPPONENTS}
                attempts = {n:[] for n in OPPONENTS}
                def score():
                    totals = {n:summarize(games[n], audits[n], attempts[n],
                        [k for k in expected if k[0] == n]) for n in OPPONENTS}
                    save(out/(phase+'-summary.json'), dict(results=totals, games=games, audits=audits))
                    state['stages'].update({phase+':'+n:t for n,t in totals.items()}); record()
                    return totals
                score()
                for name, seed, color in expected:
                    verify_files(plan); prerequisites(plan); hardware_gate()
                    label = f'{phase}-{name}-{seed}-{color}'
                    record(status='waiting for host readiness', pending=label, active=None)
                    admission.wait(label)
                    attempt = dict(id=label, stage=phase, opponent=name, seed=seed, color=color, status='running')
                    attempts[name].append(attempt); state['attempts'].append(attempt)
                    record(status='running', pending=None, active=label)
                    folder = out/'matches'/label
                    try:
                        result = run_logged([runtime['python'], ROOT/'benchmarks/misty_thp/launch.py',
                            '--mode','off','--',runtime['python'],ROOT/'benchmarks/misty_goal_roster/match.py',
                            '--plan',args.plan.resolve(),'--stage',phase,'--opponent',name,
                            '--seed',seed,'--color',color,'--output',folder/'game'], folder, 0,
                            timeout=plan[phase]['maxGameSeconds'], slot_fd=fd)
                        attempt.update(result, status='completed' if result['returncode'] == 0 else 'failed')
                    except BaseException as exc:
                        attempt.update(status='failed', error=repr(exc)); record(active=None); raise
                    record(active=None)
                    summary = folder/'game/summary.json'
                    if summary.exists():
                        game = read(summary)['games'][0]
                        game['replay'] = str((folder/'game'/game['replay']).relative_to(out))
                        games[name].append({k:v for k,v in game.items() if k != 'metrics'})
                    audit_path = folder/'game/audit.json'
                    if audit_path.exists(): audits[name].append(read(audit_path))
                    totals = score()  # Count failures before stopping; no silent retries.
                    assert result['returncode'] == 0 and result['peakProcessTreeRssBytes'] < 6*1024**3
                    assert totals[name]['cleanAudits'], label
                    verify_files(plan); prerequisites(plan)
                assert all(not t['partial'] and t['cleanAudits'] for t in totals.values())
            passed = all_opponents_pass(totals)
            save(out/'gate.json', dict(completed=True, allOpponentScoreGatesPassed=passed,
                scores=totals, goalAchieved=False, confirmationPassed=False, defaultChanged=False,
                limitation='Fresh five-opponent scores are not independent confirmation, replication or promotion.'))
            record(status='completed; independent review required', allOpponentScoreGatesPassed=passed)
    except BaseException as exc:
        record(status='failed; preserve evidence and stop', error=repr(exc), active=None)
        raise


if __name__ == '__main__':
    main()
