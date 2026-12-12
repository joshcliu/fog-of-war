"""Independent, engine-free terminal audit of the complete A/B/AB screen."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_tactical_refresh.game_review import transaction
from benchmarks.misty_tactical_refresh.decision_review import decision


def read(path): return json.loads(Path(path).read_text())
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def interval(games):
    pairs = {}
    for game in games: pairs.setdefault(game['seed'], []).append(game['score'])
    assert len(pairs) == 12 and all(len(p) == 2 for p in pairs.values())
    values = [sum(p)/2 for _, p in sorted(pairs.items())]
    rng = random.Random(0)
    samples = sorted(sum(rng.choice(values) for _ in values)/len(values) for _ in range(10000))
    return [samples[249], samples[9749]]


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True); args = parser.parse_args()
    plan = read(args.plan); out = ROOT/plan['output']
    assert read(out/'protocol.json') == plan and plan['arms'] == ['a', 'b', 'ab']
    progress = read(out/'progress.json'); gate = read(out/'gate.json')
    assert progress['status'] == 'completed; no promotion' and not progress['partial']
    assert gate['integrityPassed'] and gate['complete']
    assert not any(gate[k] for k in ('confirmationPassed', 'fiveOpponentGoalSatisfied', 'defaultChanged'))
    contracts = read(out/'selection-contracts.json')
    assert contracts['passed'] and contracts['rejectedCases'] >= 11
    pins = dict(plan['hashes'])
    for path in plan['artifactManifests']:
        for name, digest in read(ROOT/path)['hashes'].items():
            assert name not in pins or pins[name] == digest
            pins[name] = digest
    generated = read(out/'frozen-manifest.json')['generatedHashes']
    # Source and fetched inputs can be inspected locally without running bots.
    # Linux native artifacts stay on Sketch5: explicitly audit their complete
    # pre/post remote hash receipts, rather than claim to rehash them locally.
    for name, digest in {**plan['hashes'], **generated}.items(): assert sha(ROOT/name) == digest, name
    assert read(out/'verified-inputs-before.json')['hashes'] == pins
    assert read(out/'verified-inputs-after.json')['hashes'] == {**pins, **generated}
    labels = [f"{g['arm']}-screen-{g['seed']}-{g['color']}" for g in plan['games']]
    assert len(labels) == len(set(labels)) == len(progress['games']) == 72
    assert [a['label'] for a in progress['attempts']] == labels
    records = []; evidence = {}; totals = {}
    for spec, label, game, attempt in zip(plan['games'], labels, progress['games'], progress['attempts'], strict=True):
        folder = out/label/'game'; execution = read(out/label/'execution.json')
        assert attempt['status'] == 'completed' and attempt['returncode'] == 0
        assert all(attempt[k] == v for k, v in execution.items())
        assert execution['peakProcessTreeRssBytes'] < 6*1024**3
        summary = read(folder/'summary.json')['games']; audit = read(folder/'audit.json')
        assert len(summary) == 1
        original = summary[0]
        assert audit['passed'] and audit['candidateForfeits'] == audit['opponentForfeits'] == 0
        assert original['failure'] is None and original['score'] in (0., .5, 1.)
        for key in ('seed', 'color', 'score', 'result', 'reason', 'failure', 'plies', 'seconds'):
            assert original[key] == game[key]
        assert game['arm'] == spec['arm'] and game['stage'] == 'screen'
        assert game['seed'] == spec['seed'] and game['color'] == spec['color']
        expected_score = (.5 if original['result'] == '1/2-1/2' else
            float(original['result'] == ('1-0' if spec['color'] == 'white' else '0-1')))
        assert original['score'] == expected_score
        replay_path = folder/original['replay']; replay = read(replay_path)
        assert replay['result'] == original['result'] and replay['reason'] == original['reason']
        assert replay['timeControl'] == dict(baseSeconds=180., incrementSeconds=2.)
        frames = replay['frames']; assert [f['ply'] for f in frames] == list(range(original['plies']+1))
        counts = {}
        for name, suffix in [('candidate', '-metrics.jsonl'), ('parent', '-opponent-metrics.jsonl')]:
            path = folder/(str(spec['seed'])+'-'+spec['color']+suffix)
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            side = spec['color'] if name == 'candidate' else ('black' if spec['color'] == 'white' else 'white')
            assert [row['ply'] for row in rows] == list(range(int(side == 'black'), original['plies'], 2))
            for row in rows:
                ply = row['ply']; assert row['move'] == frames[ply+1]['move']
                decision(row)
                if name == 'candidate':
                    if spec['arm'] in ('b', 'ab'): transaction(row)
                    else: assert 'tacticalRefresh' not in row
                    if spec['arm'] in ('a', 'ab'):
                        assert row['controlledGrowth'] == dict(enabled=True, expansionBudget=100,
                            softSelection=True, refineAtNodeCeiling=True, defaultChanged=False)
                    else: assert 'controlledGrowth' not in row
                else: assert 'controlledGrowth' not in row and 'tacticalRefresh' not in row
            counts[name] = dict(decisions=len(rows), emergencies=sum(r['source'] == 'emergency' for r in rows))
            key = 'candidateEmergencyDecisions' if name == 'candidate' else 'opponentEmergencyDecisions'
            assert counts[name]['emergencies'] == audit[key]
            evidence[str(path.relative_to(ROOT))] = sha(path)
        for path in (replay_path, folder/'audit.json', folder/'summary.json'):
            evidence[str(path.relative_to(ROOT))] = sha(path)
        records.append(dict(arm=spec['arm'], seed=spec['seed'], color=spec['color'],
            score=original['score'], plies=original['plies'], reason=original['reason'], **counts))
    for arm in plan['arms']:
        games = [g for g in records if g['arm'] == arm]
        assert len(games) == 24 and sum(g['color'] == 'white' for g in games) == 12
        pairs = {g['seed']: {x['color'] for x in games if x['seed'] == g['seed']} for g in games}
        assert len(pairs) == 12 and all(colors == {'white', 'black'} for colors in pairs.values())
        scores = [g['score'] for g in games]
        total = dict(games=24, points=sum(scores), wins=scores.count(1.), draws=scores.count(.5),
            losses=scores.count(0.), pairedBootstrap95=interval(games))
        for key in ('games', 'points', 'wins', 'draws', 'losses'): assert total[key] == gate['results'][arm][key]
        totals[arm] = total
    eligible = [arm for arm in plan['selectionTieOrder'] if totals[arm]['points'] >= 15]
    selected = max(eligible, key=lambda arm: totals[arm]['points']) if eligible else None
    assert gate['eligible'] == eligible and gate['selected'] == progress['selected'] == selected
    result = dict(passed=True, checkedAt=datetime.now(timezone.utc).isoformat(),
        games=records, totals=totals, selected=selected, candidateForfeits=0, opponentForfeits=0,
        evidenceHashes=evidence, sourceAndArtifactPins=len(pins), generatedPins=len(generated),
        localSourcePinsRehashed=len(plan['hashes']), completeRemoteArtifactReceiptsChecked=True,
        confirmationPassed=False, fiveOpponentGoalSatisfied=False, defaultChanged=False,
        intervalNote='Descriptive 10000-resample pair bootstrap, Random(0), empirical 2.5/97.5 percentiles; screening selected among three candidates, not confirmatory evidence.')
    with args.output.open('x') as stream: json.dump(result, stream, indent=2); stream.write('\n')
    print(json.dumps({k: v for k, v in result.items() if k not in ('games', 'evidenceHashes')}))


if __name__ == '__main__': main()
