"""Audit the failed V2 corpus without waiving or changing its timing gate.

The original private-record check ends with its logging-time assertion. Catch
only that exact failure, record it, and continue the remaining game checks.
This produces a failed-study integrity report, never training admission.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]


def read(p): return json.loads(p.read_text())
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--output', type=Path, required=True)
    args = ap.parse_args()
    path = ROOT/'benchmarks/plans/sketch5-belief-value-corpus-2026-11-12-v2.json'
    plan = read(path); out = ROOT/plan['output']
    sys.path.append(str(ROOT/plan['payload']/'runtime/site-packages'))
    from benchmarks.belief_value import audit
    from benchmarks.continual_search.startup_admission import audit as startup_audit
    assert {n: sha(ROOT/n) for n in plan['hashes']} == plan['hashes']
    manifest = read(out/'manifest.json'); before = read(out/'inputs-before.json')
    assert manifest['protocolSha256'] == sha(path) and before == manifest['hashes']
    assert before == read(out/'inputs-after.json')
    assert all(before[n] == v for n,v in (plan['hashes'] | plan['remoteHashes']).items())
    terminal = read(out/'terminal.json')
    assert terminal['failed'] and terminal['provenancePassed']
    progress = read(out/'progress.json'); assert progress['status'] == 'failed'
    hw = read(out/'hardware.json')
    cpus = [c for lane in hw['lanes'] for c in lane]
    assert len(set(cpus)) == len(cpus) == 4*hw['workers'] and hw['workers'] <= 32
    prior_path = ROOT/'results/belief-value-corpus-review-2026-11-12-v2-partial-3.json'
    prior = read(prior_path)
    assert prior['passed'] and prior['partial'] and prior['study'] == plan['id']
    assert {q['id'] for q in prior['closedQualifications']} == {q['id'] for q in plan['qualification']}
    original = audit.private_record; violations = []; context = {}

    def reporting_check(record, row, view, side):
        try:
            original(record, row, view, side)
        except AssertionError as error:
            assert str(error) == 'Logging exceeded 50ms budget', repr(error)
            assert row['beliefLogging']['seconds'] > .05
            violations.append(dict(game=context['id'], side=side, ply=row['ply'],
                loggingSeconds=row['beliefLogging']['seconds'], captureSeconds=record['captureSeconds'],
                sampleSize=len(record['boards']), bytes=row['beliefLogging']['bytes'],
                source=row['source'], population=record['population']))

    audit.private_record = reporting_check
    games = []; startup_paths = []; covered = []; private_turns = 0; all_times = []
    try:
        for stage in ('qualification', 'smoke', 'parents'):
            for i,spec in enumerate(plan[stage]):
                folder = out/(stage+'-'+spec['id'])
                if not folder.exists(): continue
                execution = read(folder/'execution.json')
                assert execution['stage'] == stage and execution['index'] == i and execution['spec'] == spec
                assert execution['cpus'] == hw['lanes'][execution['lane']]
                assert not execution['timedOut']
                covered.append((stage,i))
                if stage == 'qualification':
                    assert execution['ok'] and execution['returncode'] == 0
                    continue  # Fully independently reviewed in the linked partial-3 report.
                assert read(folder/'process-policy.json') == dict(thpDisabled=True,state=1)
                command = execution['command']; j = command.index('--mode')
                assert command[j+1:j+3] == ['off','--']
                replay = read(folder/'replay.json')
                metrics = {s: [json.loads(x) for x in (folder/(s+'-metrics.jsonl')).read_text().splitlines()]
                           for s in ('white','black')}
                kinds = dict(white='v5' if spec['white'] else spec['opponent'],
                             black=spec['opponent'] if spec['white'] else 'v5')
                private = {s:audit.check_hashes(folder/(s+'-belief.jsonl'),metrics[s]) for s in kinds if kinds[s]=='v5'}
                context['id'] = spec['id']; count_before = len(violations)
                checked = audit.game(replay,metrics,private,kinds,plan,smoke=stage=='smoke')
                newly_failed = len(violations)-count_before
                if execution['ok']:
                    assert not newly_failed and execution['returncode']==0
                    assert all(read(folder/'audit.json')[k]==v for k,v in checked.items())
                else:
                    assert stage=='parents' and newly_failed and execution['returncode']==1
                    assert read(folder/'audit-failure.json') == dict(error="AssertionError('Logging exceeded 50ms budget')")
                summary=read(folder/'summary.json')
                assert all(summary[k]==v for k,v in spec.items())
                assert summary['result']==replay['result'] and not summary['failedSide']
                games.append(summary); private_turns += checked['loggedDecisions']
                all_times.extend(row['beliefLogging']['seconds'] for s in private for row in metrics[s])
                startup_paths.append(folder/'startup-admission.jsonl')
        assert set(covered)=={(x['stage'],x['index']) for x in progress['attempts']}
        assert len(covered)==len(progress['attempts'])
        assert len({v['game'] for v in violations})==sum(not x['ok'] for x in progress['attempts'])==5
        parents=[g for g in games if g['stage']=='parents']; times=sorted(all_times)
        report=dict(study=plan['id'],integrityPassed=True,studyPassed=False,trainingAdmission=False,
            qualificationReview=str(prior_path.relative_to(ROOT)),qualificationReviewSha256=sha(prior_path),
            qualificationCases=8,smokeGames=len(games)-len(parents),parentGames=len(parents),
            unattemptedParents=len(plan['parents'])-len(parents),forfeits=0,
            parentCensored=sum(g['censored'] for g in parents),privateTurns=private_turns,
            loggingViolations=violations,medianLoggingSeconds=times[len(times)//2],
            p99LoggingSeconds=times[int(.99*len(times))],maxLoggingSeconds=max(times),
            localPins=len(plan['hashes']),remotePins=len(before),startup=startup_audit(startup_paths,2),
            protocolSha256=sha(path),reviewerSha256=sha(Path(__file__)),modelTrained=False,strengthEvidence=False)
        with args.output.open('x') as f: json.dump(report,f,indent=2);f.write('\n')
        print(json.dumps({k:v for k,v in report.items() if k!='startup'},indent=2))
    finally:
        audit.private_record=original


if __name__=='__main__':main()
