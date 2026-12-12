"""Passive independent completion/provenance review; no native engine calls."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]


def read(path): return json.loads(Path(path).read_text())
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def review(plan_path):
    plan = read(plan_path); out = ROOT/plan['output']
    assert read(out/'protocol.json') == plan
    progress = read(out/'progress.json')
    state = read(ROOT/'results/local-jobs'/plan['id']/'state.json')
    assert state['status'] == progress['status'] == 'completed' and state['returncode'] == 0
    assert state['planSha256'] == sha(plan_path)
    assert datetime.fromisoformat(plan['registeredAt']) < datetime.fromisoformat(state['startedAt'])
    expected = ['contracts'] + [f'case-{i}' for i in range(len(plan['cases']))]
    assert [r['id'] for r in progress['attempts']] == expected
    for a in progress['attempts']:
        assert a['status'] == 'completed' and a['returncode'] == 0 and a['error'] is None
        assert 0 < a['seconds'] <= plan['childSeconds']+1
        assert 0 < a['peakRssBytes'] < 6*1024**3
    for name, digest in plan['hashes'].items():
        assert sha(ROOT/name) == digest, name
        if name.startswith('benchmarks/'):
            assert sha(out/'source-snapshot'/name) == digest
    c = read(out/'contracts/result.json')
    assert c['passed'] and c['independentFogOracle'] and c['staleEndpointRejected'] and c['containsEnPassant']
    assert {r['side'] for r in c['cases']} == {'white', 'black'}
    assert all(r['worlds'] > 0 for r in c['cases'])
    evidence = {}; rows = []; useful = []
    for i, name in enumerate(plan['cases']):
        f = read(ROOT/name); r = read(out/f'case-{i}/result.json'); e = plan['evidence'][i]
        assert e['input'] == name and r['id'] == f['id']
        assert r['passed'] and r['recoverySeed'] == f['recoverySeed']
        assert r['freshSeedAttempts'] == 1 and r['capacity'] == plan['capacity']
        assert r['endpoint'] == f['ply'] and r['digest'] == f['expectedDigest']
        assert r['privateHistoryOnly'] and r['queueAuditOutsideReplayTimer']
        assert not r['newGames'] and not r['strengthEvidence']
        assert set(f) == {'id', 'side', 'ply', 'observations', 'ownMoves', 'expectedDigest', 'recoverySeed'}
        original = read(ROOT/e['replay']); wire = {}; own = {}
        for event in original['protocol']['events']:
            if event['side'] != f['side'] or event['ply'] > f['ply']: continue
            text = event['text']; ply = event['ply']
            if event['direction'] == 'input' and len(text) == 64 and set(text) <= set('?-PNBRQKpnbrqk'):
                assert ply not in wire; wire[ply] = text
            elif event['direction'] == 'output' and text.startswith('move ') and ply < f['ply']:
                own[str(ply)] = text.split()[1]
        assert f['observations'] == [wire[j] for j in range(f['ply']+1)] and own == f['ownMoves']
        metric = next(json.loads(line) for line in (ROOT/e['metrics']).read_text().splitlines()
                      if json.loads(line)['ply'] == f['ply'])
        assert metric['digest'] == r['digest'] and metric['enumerationComplete']
        assert metric['currentWorlds'] == metric['inputWorlds'] == 0 and metric['truncated']
        assert metric['source'] == 'emergency'
        ms = r['milestones']
        assert [m['budgetSeconds'] for m in ms] == plan['cumulativeSeconds'][:len(ms)]
        for m in ms:
            assert math.isfinite(m['elapsedSeconds']) and m['elapsedSeconds'] <= m['budgetSeconds']+plan['elapsedSlackSeconds']
            assert m['snapshot']['digest'] == r['digest'] and m['snapshot']['endpoint'] == f['ply']
            assert m['snapshot']['size'] == m['currentWorlds']
        assert r['preparationSeconds'] <= ms[0]['elapsedSeconds'] <= r['replaySeconds']
        assert r['replaySeconds'] <= plan['cumulativeSeconds'][-1]+plan['elapsedSlackSeconds']
        assert len(r['currentWitnesses']) == min(plan['targetWorlds'], ms[-1]['currentWorlds'])
        first = r['firstWitnessSeconds']
        assert first is None or (math.isfinite(first) and 0 <= first <= r['replaySeconds'])
        assert (first is not None) == bool(r['currentWitnesses'])
        if first is not None and first <= plan['firstWitnessGateSeconds']: useful.append(r['id'])
        for path in (out/f'case-{i}/result.json', out/f'case-{i}/identity.json', ROOT/name): evidence[str(path.relative_to(ROOT))] = sha(path)
        for k, v in read(out/f'case-{i}/identity.json').items(): assert plan['hashes'][k] == v
        rows.append(dict(id=r['id'], firstWitnessSeconds=first, finalWorlds=ms[-1]['currentWorlds'],
                         replaySeconds=r['replaySeconds'], offlineQueueAuditSeconds=r['offlineQueueAuditSeconds'],
                         complete=ms[-1]['complete'], truncated=ms[-1]['truncated']))
    gate = read(out/'gate.json'); useful_passed = len(useful) >= plan['minimumUsefulCases']
    assert gate['passed'] == useful_passed and gate['usefulCases'] == useful
    assert gate['completed'] and gate['integrityPassed']
    assert not any(gate[k] for k in ('newGames', 'strengthEvidence', 'defaultChanged', 'automaticGameLaunch'))
    old = read(ROOT/'results/local-jobs/local-misty-cold-replay-2026-11-11-v1/state.json')
    assert old['status'] == 'failed' and old['returncode'] != 0
    return dict(passed=True, checkedAt=datetime.now(timezone.utc).isoformat(),
        planSha256=sha(plan_path), reviewerSha256=sha(__file__), processes=len(expected),
        cases=rows, usefulnessPassed=useful_passed, evidenceHashes=evidence,
        v1FailurePreserved=True, engineCalls=0, strengthEvidence=False, defaultChanged=False,
        limitations='Two selected development prefixes; native prefix checks and small independent Fog oracle precede timing. No playing or Linux strength claim.')


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True); a = p.parse_args()
    result = review(a.plan)
    with a.output.open('x') as h: json.dump(result, h, indent=2); h.write('\n')
    print(json.dumps({k: result[k] for k in ('passed', 'processes', 'usefulnessPassed', 'cases')}))


if __name__ == '__main__': main()
