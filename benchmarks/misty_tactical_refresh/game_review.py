"""Engine-free closed-ledger inspection of B/AB ordinary-history safety games."""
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
    a = p.parse_args(); plan = read(a.plan); out = ROOT/plan['output']
    assert read(out/'protocol.json') == plan
    progress = read(out/'progress.json'); gate = read(out/'gate.json')
    assert not progress['partial'] and gate['passed'] and gate['safetyGatePassed']
    assert progress['games'] == gate['games'] and len(progress['games']) == plan['expectedGames']
    assert not gate['strengthEvidence'] and not gate['selected'] and not gate['defaultChanged']
    for name, sha in plan['hashes'].items(): assert digest(ROOT/name) == sha, name
    generated = read(out/'frozen-manifest.json')['generatedHashes']
    for name, sha in generated.items(): assert digest(ROOT/name) == sha, name
    labels = [f"{x['arm']}-{x['stage']}-{x['seed']}-{x['color']}" for x in plan['games']]
    assert [x['label'] for x in progress['attempts']] == ['transaction-audit-contracts', *labels]
    for attempt in progress['attempts']:
        assert attempt['status'] == 'completed' and attempt['returncode'] == 0
        assert attempt['peakProcessTreeRssBytes'] < 6*1024**3
        assert all(attempt[k] == v for k, v in read(out/attempt['label']/'execution.json').items())
    contracts = read(out/'transaction-audit-contracts/result.json')
    assert contracts['passed'] and contracts['acceptedRows'] == 8 and contracts['rejectedCorruptions'] >= 18
    assert contracts['fixtureProjectionOnly'] and contracts['liveGameEndpointGateUnchanged']
    assert len(contracts['projections']) == 8
    records = []; evidence = {}
    for spec, label, game in zip(plan['games'], labels, progress['games'], strict=True):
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
                assert row['source'] in ('search', 'search_checkpoint', 'emergency')
                assert row['error'] is None and math.isfinite(row['decisionSeconds'])
                assert 0 <= row['decisionSeconds'] <= row['budgetSeconds']+.1
                assert len(row['roots']) <= 32 and row['treeNodes'] <= 8192
                assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
                assert row['endpoint'] == ply == row['snapshot']['endpoint']
                assert row['digest'] == row['snapshot']['digest']
                if row['source'] != 'emergency':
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
                searched=sum(r['source'] != 'emergency' for r in rows),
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
        evidenceHashes=evidence, candidateForfeits=0, opponentForfeits=0, scores=scores,
        strengthEvidence=False, selected=False, defaultChanged=False,
        limitations=['Only four normal-clock games per arm; all games were registered as safety, not strength.',
            'The remote referee audited legality, private wire, startup and charged clocks.',
            'All failures and emergency decisions count; no result is omitted based on outcome.'])
    with a.output.open('x') as f: json.dump(report, f, indent=2); f.write('\n')
    print(json.dumps({k: v for k, v in report.items() if k not in ('games', 'evidenceHashes', 'limitations')}))


if __name__ == '__main__': main()
