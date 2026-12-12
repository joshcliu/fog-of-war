"""Engine-free closed-ledger audit of all eight controlled-growth safety games."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(path): return json.loads(Path(path).read_text())
def digest(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args(); plan = read(a.plan); out = ROOT/plan['output']
    assert read(out/'protocol.json') == plan
    progress = read(out/'progress.json'); gate = read(out/'gate.json')
    assert not progress['partial'] and gate['passed'] and gate['safetyGatePassed']
    assert progress['games'] == gate['games'] and len(progress['games']) == 8
    assert not gate['strengthEvidence'] and not gate['selected'] and not gate['defaultChanged']
    for name, sha in plan['hashes'].items(): assert digest(ROOT/name) == sha, name
    generated = read(out/'frozen-manifest.json')['generatedHashes']
    for name, sha in generated.items(): assert digest(ROOT/name) == sha, name
    expected = [f"{x['stage']}-{x['seed']}-{x['color']}" for x in plan['games']]
    assert [x['label'] for x in progress['attempts']] == expected
    records = []; evidence = {}
    for spec, attempt, game in zip(plan['games'], progress['attempts'], progress['games'], strict=True):
        label = attempt['label']; folder = out/label/'game'
        assert attempt['status'] == 'completed' and attempt['returncode'] == 0
        assert attempt['peakProcessTreeRssBytes'] < 6*1024**3
        assert all(attempt[k] == v for k, v in read(out/label/'execution.json').items())
        summary = read(folder/'summary.json')['games']; assert len(summary) == 1
        original = summary[0]; audit = read(folder/'audit.json')
        for key in ('seed', 'color', 'score', 'result', 'reason', 'failure', 'plies', 'seconds'):
            assert original[key] == game[key], (label, key)
        assert original['seed'] == spec['seed'] and original['color'] == spec['color']
        assert audit['passed'] and audit['candidateForfeits'] == audit['opponentForfeits'] == 0
        assert original['failure'] is None and original['score'] in (0., .5, 1.)
        replay_path = folder/original['replay']; replay = read(replay_path)
        assert replay['result'] == original['result'] and replay['reason'] == original['reason']
        assert len(replay['frames']) == original['plies']+1
        frames = {f['ply']: f for f in replay['frames']}
        assert list(frames) == list(range(len(frames)))
        totals = {}
        for arm, suffix in [('candidate', '-metrics.jsonl'), ('parent', '-opponent-metrics.jsonl')]:
            path = folder/(str(spec['seed'])+'-'+spec['color']+suffix)
            rows = [json.loads(s) for s in path.read_text().splitlines()]
            side = spec['color'] if arm == 'candidate' else ('black' if spec['color'] == 'white' else 'white')
            assert len(rows) == sum(i % 2 == (side == 'black') for i in range(original['plies']))
            assert [r['ply'] for r in rows] == [i for i in range(original['plies']) if i % 2 == (side == 'black')]
            for row in rows:
                ply = row['ply']; assert row['move'] == frames[ply+1]['move']
                assert row['source'] in ('search', 'search_checkpoint', 'emergency')
                assert row['error'] is None and math.isfinite(row['decisionSeconds'])
                assert 0 <= row['decisionSeconds'] <= row['budgetSeconds']+.1
                assert len(row['roots']) <= 32 and row['treeNodes'] <= 8192
                assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
                if row['source'] != 'emergency':
                    assert row['iterations'] > 0 and row['currentWorlds'] > 0 and row['kingGuard']['completed']
                    assert all(g['completed'] or g['input'] == g['output'] for g in row['guards'])
                if arm == 'candidate':
                    assert row['controlledGrowth'] == dict(enabled=True, expansionBudget=100,
                        softSelection=True, refineAtNodeCeiling=True, defaultChanged=False)
                else: assert 'controlledGrowth' not in row
            totals[arm] = dict(decisions=len(rows), emergencies=sum(r['source'] == 'emergency' for r in rows),
                searched=sum(r['source'] != 'emergency' for r in rows),
                incompleteEmpty=sum(r['source'] == 'emergency' and not r['enumerationComplete'] for r in rows),
                maxSeconds=max(r['decisionSeconds'] for r in rows),
                maxNodes=max(r['treeNodes'] for r in rows))
            key = 'candidateEmergencyDecisions' if arm == 'candidate' else 'opponentEmergencyDecisions'
            assert totals[arm]['emergencies'] == audit[key]
            evidence[str(path.relative_to(ROOT))] = digest(path)
        for path in (replay_path, folder/'audit.json', folder/'summary.json'):
            evidence[str(path.relative_to(ROOT))] = digest(path)
        records.append(dict(stage=spec['stage'], seed=spec['seed'], color=spec['color'],
            score=original['score'], reason=original['reason'], plies=original['plies'], **totals))
    report = dict(passed=True, checkedAt=datetime.now(timezone.utc).isoformat(),
        games=records, sourcePinsVerified=len(plan['hashes']), generatedPinsVerified=len(generated),
        evidenceHashes=evidence, candidateForfeits=0, opponentForfeits=0,
        shortClockPoints=sum(r['score'] for r in records if r['stage'] == 'smoke'),
        normalClockPoints=sum(r['score'] for r in records if r['stage'] == 'screen'),
        strengthEvidence=False, selected=False, defaultChanged=False,
        limitations=['Only four normal-clock games; all eight were registered as safety, not strength.',
            'This audit checks immutable evidence and every recorded decision; the remote referee performed legality/clock/guard checks.',
            'Fallback episodes and losses count; no result is omitted based on outcome.'])
    with a.output.open('x') as f: json.dump(report, f, indent=2); f.write('\n')
    print(json.dumps({k: v for k, v in report.items() if k not in ('games', 'evidenceHashes', 'limitations')}))


if __name__ == '__main__': main()
