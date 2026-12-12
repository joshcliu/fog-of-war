"""Closed-log risk changes across the full Linux cohort; no decisions executed."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(plan_path, output):
    plan = read(plan_path)
    assert not output.exists()
    for name, digest in plan['hashes'].items():
        assert sha(ROOT/name) == digest, name
    assert read(ROOT/plan['prerequisite'])['passed']
    base = ROOT/plan['sourceOutput']
    counts, records, games = Counter(), [], 0
    for opponent, cohort in read(base/'screen-summary.json')['games'].items():
        assert len(cohort) == 24
        for game in cohort:
            games += 1
            replay = base/game['replay']
            path = replay.with_name(replay.stem+'-metrics.jsonl')
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            for index, row in enumerate(rows):
                counts['decisions'] += 1
                king = row.get('kingGuard') or {}
                if not king.get('completed'):
                    counts['noCompletedKingTable'] += 1
                    continue
                assert king['endpoint'] == row['endpoint'] and king['digest'] == row['digest']
                table, n = king['counts'], king['worlds']
                assert all(used == n and 0 <= danger <= used for used, danger in table.values())
                final = table.get(row['move'])
                terminal = index == len(rows)-1 and game['score'] == 0 and game['reason'] == 'King capturable'
                # Compare each guard with its own input and with the actually
                # published move; do not claim a counterfactual game outcome.
                for guard in row.get('guards', []):
                    counts[guard['name']+':calls'] += 1
                    if not guard['completed']:
                        counts[guard['name']+':incomplete'] += 1
                        continue
                    before, after = guard['input'], guard['output']
                    if before == after:
                        continue
                    a, b = table.get(before), table.get(after)
                    counts[guard['name']+':changed'] += 1
                    if not a or not b or not a[0] or not b[0] or not final or not final[0]:
                        counts[guard['name']+':unscorable'] += 1
                        continue
                    increase = b[1]*a[0] > a[1]*b[0]
                    surviving = final[1]*a[0] > a[1]*final[0]
                    counts[guard['name']+':increasedRisk'] += increase
                    counts[guard['name']+':increasedStillPublished'] += increase and surviving
                    counts[guard['name']+':increasedTerminalLoss'] += increase and surviving and terminal
                    values = king['values']
                    records.append(dict(opponent=opponent, seed=game['seed'], side=game['color'],
                        ply=row['ply'], gamePoints=game['score'], stage=guard['name'],
                        before=before, after=after, published=row['move'], beforeRisk=a,
                        afterRisk=b, publishedRisk=final, riskIncreased=increase,
                        publishedRiskHigher=surviving, zeroToPositive=a[1] == 0 < b[1],
                        beforeValue=values.get(before), afterValue=values.get(after),
                        terminalKingLoss=terminal, currentWorlds=row['currentWorlds'],
                        sampledWorlds=n, allRetainedScanned=n == row['currentWorlds'],
                        source=row['source']))
    assert games == 120 and counts['decisions'] == 5830
    out = dict(checkedAt=datetime.now(timezone.utc).isoformat(), games=games, counts=dict(counts),
        changes=records, protocol=str(plan_path.relative_to(ROOT)), protocolSha256=sha(plan_path),
        sourceSha256=sha(Path(__file__)), newGames=0, strengthEvidence=False,
        limitations=['Archived completed king tables are retained-support sample fractions, not calibrated probabilities.',
            'A higher-risk replacement can have better continuation value. No alternative game or saved win is inferred.',
            'The independent table is not the original material guard sample.'])
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(out, indent=2)+'\n')
    print(json.dumps(dict(games=games, counts=dict(counts)), indent=2))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--input-protocol', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    run(a.input_protocol.resolve(), a.output.resolve())
