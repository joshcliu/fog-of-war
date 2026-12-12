"""Independent engine-free audit of the V2 pre-game admission stop.

Checks every started process and closed decision, and proves the remaining
original schedule has no game attempt. This does not pass the safety gate.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(path): return json.loads(Path(path).read_text())
def digest(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def transaction(row):
    q = row['tacticalRefresh']
    assert q['enabled'] and isinstance(q['attempted'], bool) and isinstance(q['committed'], bool)
    if not q['attempted']:
        assert not q['committed'] and not q['queries'] and not q['changedLeaves']
        return
    assert q['endpoint'] == row['endpoint'] == row['ply'] and q['digest'] == row['digest']
    assert q['rootCount'] == len(row['roots']) and 0 < q['rootCount'] <= 32
    assert 0 <= q['seconds'] <= .6
    assert len(set(q['selectedActions'])) == len(q['selectedActions']) <= 4
    if not q['committed']:
        assert not q.get('refreshedPolicyPublished')
        return
    assert row['source'] in ('search', 'search_checkpoint')
    assert 0 < q['updatedLeaves'] == q['rootCount']*len(q['selectedActions']) <= 128
    assert 0 <= q['changedLeaves'] <= q['updatedLeaves']
    assert q['requiredIterations'] == q['oldIterations']+32
    for query in q['queries']:
        assert math.isfinite(query['value']) and -1 <= query['value'] <= 1
        if query.get('source') != 'exact king-capture override':
            assert query['completedDepth4'] and query['depth'] >= 4
    if row['iterations'] >= q['requiredIterations']:
        assert q['refreshedPolicyPublished'] and q['resolvedIterations'] >= 32
    else:
        assert row['iterations'] == q['oldIterations']
        assert q.get('retainedPreviousPolicy') or row['completedPolicyRetained']


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--remote-status', type=Path, required=True)
    a = p.parse_args(); plan = read(a.plan); out = ROOT/plan['output']
    assert read(out/'protocol.json') == plan
    progress = read(out/'progress.json')
    remote = read(a.remote_status)
    age = (datetime.now(timezone.utc)-datetime.fromisoformat(remote['checkedAt'])).total_seconds()
    assert 0 <= age <= 300 and remote['host'] == 'sketch5.csail.mit.edu'
    state = next(j for j in remote['jobs'] if j['id'] == plan['id'])
    assert state['status'] == 'failed' and state['exitCode'] == 1 and not state['processPresent']
    assert progress['partial'] and progress['status'] == 'failed; preserve evidence'
    assert progress['error'] == "HostNotReady('Bounded host-readiness wait expired; no next game launched')"
    assert not (out/'gate.json').exists() and plan['expectedGames'] == 16
    assert len(progress['games']) == 14
    remaining = plan['games'][14:]
    pending = f"{remaining[0]['arm']}-{remaining[0]['stage']}-{remaining[0]['seed']}-{remaining[0]['color']}"
    assert progress['pending'] == pending and progress['active'] is None
    assert all(not (out/f"{g['arm']}-{g['stage']}-{g['seed']}-{g['color']}").exists() for g in remaining)
    admission = out/'host-admission'/(pending+'.jsonl')
    samples = [json.loads(line) for line in admission.read_text().splitlines()]
    assert samples and all(not row['eligible'] for row in samples)
    assert samples[-1]['elapsedSeconds'] >= plan['hostAdmission']['maximumWaitPerGateSeconds']-21
    assert samples[-1]['elapsedSeconds'] <= plan['hostAdmission']['maximumWaitPerGateSeconds']
    for name, sha in plan['hashes'].items(): assert digest(ROOT/name) == sha, name
    generated = read(out/'frozen-manifest.json')['generatedHashes']
    for name, sha in generated.items(): assert digest(ROOT/name) == sha, name
    labels = [f"{x['arm']}-{x['stage']}-{x['seed']}-{x['color']}" for x in plan['games'][:14]]
    assert [x['label'] for x in progress['attempts']] == ['transaction-audit-contracts', *labels]
    for attempt in progress['attempts']:
        assert attempt['status'] == 'completed' and attempt['returncode'] == 0
        assert attempt['peakProcessTreeRssBytes'] < 6*1024**3
        assert all(attempt[k] == v for k, v in read(out/attempt['label']/'execution.json').items())
    contracts = read(out/'transaction-audit-contracts/result.json')
    assert contracts['passed'] and contracts['acceptedRows'] == 8 and contracts['rejectedCorruptions'] >= 18
    assert contracts['fixtureProjectionOnly'] and contracts['liveGameEndpointGateUnchanged']
    assert len(contracts['projections']) == 8
    records = []; deadline_events = []; book_events = []
    evidence = {str(path.relative_to(ROOT)): digest(path) for path in [out/'progress.json', out/'frozen-manifest.json', admission]}
    for spec, label, game in zip(plan['games'][:14], labels, progress['games'], strict=True):
        folder = out/label/'game'; originals = read(folder/'summary.json')['games']
        assert len(originals) == 1
        original = originals[0]; audit = read(folder/'audit.json')
        for key in ('seed', 'color', 'score', 'result', 'reason', 'failure', 'plies', 'seconds'):
            assert original[key] == game[key], (label, key)
        assert game['arm'] == spec['arm'] and game['stage'] == spec['stage'] and game['safetyOnly']
        assert original['seed'] == spec['seed'] and original['color'] == spec['color']
        assert audit['passed'] and audit['candidateForfeits'] == audit['opponentForfeits'] == 0
        assert original['failure'] is None and original['score'] in (0., .5, 1.)
        replay_path = folder/original['replay']; replay = read(replay_path)
        assert replay['result'] == original['result'] and replay['reason'] == original['reason']
        assert len(replay['frames']) == original['plies']+1
        assert replay['timeControl'] == dict(baseSeconds=plan[spec['stage']]['base'],
            incrementSeconds=plan[spec['stage']]['increment'])
        frames = {f['ply']: f for f in replay['frames']}
        assert list(frames) == list(range(len(frames)))
        totals = {}
        for arm, suffix in [('candidate', '-metrics.jsonl'), ('parent', '-opponent-metrics.jsonl')]:
            path = folder/(str(spec['seed'])+'-'+spec['color']+suffix)
            rows = [json.loads(s) for s in path.read_text().splitlines()]
            side = spec['color'] if arm == 'candidate' else ('black' if spec['color'] == 'white' else 'white')
            expected = [i for i in range(original['plies']) if i % 2 == (side == 'black')]
            assert [r['ply'] for r in rows] == expected
            for row in rows:
                ply = row['ply']; assert row['move'] == frames[ply+1]['move']
                assert row['source'] in ('search', 'search_checkpoint', 'emergency', 'book')
                assert math.isfinite(row['decisionSeconds'])
                if row['error'] is not None:
                    # Classify the saved, handled deadline event; this stopped
                    # audit does not waive the original closed-review contract
                    # or pass the incomplete safety cohort.
                    assert row['error'] in ('whole-turn search deadline', 'whole-turn commit deadline')
                    assert row['searchInterrupted']
                    if row['source'] == 'search_checkpoint':
                        assert row['completedPolicyRetained'] and row['retainedCommitUsed']
                        assert row['kingGuard']['output'] == row['move']
                    else:
                        assert row['source'] == 'emergency' and not row['retainedCommitUsed']
                    deadline_events.append(dict(label=label, role=arm, ply=ply,
                        error=row['error'], source=row['source'], move=row['move'],
                        decisionSeconds=row['decisionSeconds'], budgetSeconds=row['budgetSeconds']))
                assert 0 <= row['decisionSeconds'] <= row['budgetSeconds']+.1
                assert len(row['roots']) <= 32 and row['treeNodes'] <= 8192
                assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
                assert row['endpoint'] == ply == row['snapshot']['endpoint']
                assert row['digest'] == row['snapshot']['digest']
                if row['source'] == 'book':
                    assert row['error'] is None and row['policyAction'].endswith(':pre')
                    assert row['iterations'] == 0 and not row['roots'] and row['kingGuard'] is None
                    book_events.append(dict(label=label, role=arm, ply=ply, move=row['move'],
                        policyAction=row['policyAction']))
                if row['source'] in ('search', 'search_checkpoint'):
                    assert row['iterations'] > 0 and row['currentWorlds'] > 0 and row['kingGuard']['completed']
                    assert all(g['completed'] or g['input'] == g['output'] for g in row['guards'])
                if arm == 'candidate':
                    transaction(row)
                    if spec['arm'] == 'ab':
                        assert row['controlledGrowth'] == dict(enabled=True, expansionBudget=100,
                            softSelection=True, refineAtNodeCeiling=True, defaultChanged=False)
                    else: assert 'controlledGrowth' not in row
                else: assert 'controlledGrowth' not in row and 'tacticalRefresh' not in row
            totals[arm] = dict(decisions=len(rows), emergencies=sum(r['source'] == 'emergency' for r in rows),
                searched=sum(r['source'] in ('search', 'search_checkpoint') for r in rows),
                incompleteEmpty=sum(r['source'] == 'emergency' and not r['enumerationComplete'] for r in rows),
                maxSeconds=max(r['decisionSeconds'] for r in rows),
                maxNodes=max(r['treeNodes'] for r in rows))
            if arm == 'candidate':
                totals[arm].update(refreshAttempts=sum(r['tacticalRefresh']['attempted'] for r in rows),
                    committedBatches=sum(r['tacticalRefresh']['committed'] for r in rows),
                    publishedPolicies=sum(bool(r['tacticalRefresh'].get('refreshedPolicyPublished')) for r in rows))
                q = audit['tacticalRefresh']; assert q['allTransactionChecksPassed']
                assert q['attempts'] == totals[arm]['refreshAttempts']
                assert q['committedBatches'] == totals[arm]['committedBatches']
                assert q['publishedPolicies'] == totals[arm]['publishedPolicies']
            key = 'candidateEmergencyDecisions' if arm == 'candidate' else 'opponentEmergencyDecisions'
            assert totals[arm]['emergencies'] == audit[key]
            evidence[str(path.relative_to(ROOT))] = digest(path)
        for path in (replay_path, folder/'audit.json', folder/'summary.json'):
            evidence[str(path.relative_to(ROOT))] = digest(path)
        records.append(dict(arm=spec['arm'], stage=spec['stage'], seed=spec['seed'], color=spec['color'],
            score=original['score'], reason=original['reason'], plies=original['plies'], **totals))
    scores = {arm: {stage: dict(games=sum(r['arm'] == arm and r['stage'] == stage for r in records),
        points=sum(r['score'] for r in records if r['arm'] == arm and r['stage'] == stage))
        for stage in ('smoke', 'screen')} for arm in plan['eligibleArms']}
    report = dict(passed=True, checkedAt=datetime.now(timezone.utc).isoformat(),
        games=records, sourcePinsVerified=len(plan['hashes']), generatedPinsVerified=len(generated),
        safetyGatePassed=False, partial=True, stoppedBeforeGame=15, remainingSchedule=remaining,
        handledDeadlineEvents=deadline_events, originalClosedReviewerWouldRejectDeadlineEvents=True,
        bookEvents=book_events, originalClosedReviewerWouldRejectBookEvents=True,
        failureKind='host admission before process launch', failedGameAttempts=0,
        admissionSamples=len(samples), latestHostSample=samples[-1], remoteTerminalState=state,
        remoteCheckedAt=remote['checkedAt'], analysisSourceSha256=digest(Path(__file__)),
        evidenceHashes=evidence, candidateForfeits=0, opponentForfeits=0, scores=scores,
        strengthEvidence=False, selected=False, defaultChanged=False,
        limitations=['Only14/16 registered safety games completed; this passing stop audit does not pass safety or authorize continuation.',
            'The remote referee audited legality, private wire, startup and charged clocks.',
            'All failures and emergency decisions count; no result is omitted based on outcome.'])
    with a.output.open('x') as f: json.dump(report, f, indent=2); f.write('\n')
    print(json.dumps({k: v for k, v in report.items() if k not in ('games', 'evidenceHashes', 'limitations', 'latestHostSample', 'remoteTerminalState')}))


if __name__ == '__main__': main()
