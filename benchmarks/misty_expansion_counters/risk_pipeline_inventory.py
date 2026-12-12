"""Read-only census of guard overrides in a closed, independently audited screen.

Only archived arithmetic is performed. No chess library, engine, referee or
counterfactual continuation is executed. Recorded sample fractions are not
calibrated probabilities, and avoided exposure is not credited as a win.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT/'results/macos-expansion-statistics-screen-2026-11-06-v1'
AUDIT = ROOT/'results/macos-expansion-statistics-screen-review-2026-11-06-v1/gate.json'
OUTPUT = ROOT/'results/expansion-risk-pipeline-inspection-2026-11-07/inventory.json'


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    audit = read(AUDIT)
    assert audit['passed'] and len(audit['games']) == 24
    assert read(BASE/'progress.json')['status'] == 'completed'
    assert not OUTPUT.exists(), 'Preserve the existing census'
    counts = Counter()
    changes, endings, provenance = [], [], {str(AUDIT.relative_to(ROOT)):sha(AUDIT)}
    for entry in audit['games']:
        spec = entry['spec']
        folder = BASE/f"screen-{spec['seed']}-{spec['color']}"
        for name, expected in entry['inputHashes'].items():
            path = folder/name
            assert sha(path) == expected, str(path)
            provenance[str(path.relative_to(ROOT))] = expected
        summary = read(folder/'summary.json')
        for role in ('candidate', 'parent'):
            rows = [json.loads(line) for line in (folder/f'{role}.jsonl').read_text().splitlines()]
            points = summary['score'] if role == 'candidate' else 1-summary['score']
            for index, row in enumerate(rows):
                counts[f'{role}:decisions'] += 1
                king = row.get('kingGuard') or {}
                if not king.get('completed'):
                    counts[f'{role}:noCompleteRiskTable'] += 1
                    continue
                assert king['endpoint'] == row['endpoint'] and king['digest'] == row['digest']
                table = king['counts']
                n = king['worlds']
                assert all(used == n and 0 <= danger <= used for used, danger in table.values())
                final = table.get(row['move'])
                terminal_loss = points == 0 and index == len(rows)-1 and summary['reason'] == 'King capturable'
                if terminal_loss:
                    risks = [danger/used for used, danger in table.values() if used]
                    endings.append(dict(game=folder.name, role=role, ply=row['ply'],
                        move=row['move'], finalRisk=final, minimumRisk=min(risks) if risks else None,
                        zeroRiskActions=[m for m, c in table.items() if c == [n, 0]],
                        currentWorlds=row['currentWorlds'], sampleWorlds=n,
                        fullRetainedCensus=n == row['currentWorlds']))
                for guard in row.get('guards', []):
                    name = guard['name']
                    counts[f'{role}:{name}:calls'] += 1
                    if not guard.get('completed'):
                        counts[f'{role}:{name}:incomplete'] += 1
                        continue
                    before, after = guard['input'], guard['output']
                    if before == after:
                        continue
                    counts[f'{role}:{name}:changed'] += 1
                    a, b = table.get(before), table.get(after)
                    if a is None or b is None or not a[0] or not b[0]:
                        counts[f'{role}:{name}:unscorableChange'] += 1
                        continue
                    increases = b[1]*a[0] > a[1]*b[0]
                    safe_to_risky = a[1] == 0 < b[1]
                    counts[f'{role}:{name}:riskIncreased'] += increases
                    counts[f'{role}:{name}:zeroToPositive'] += safe_to_risky
                    values = king['values']
                    record = dict(game=folder.name, role=role, gamePoints=points,
                        ply=row['ply'], stage=name, input=before, output=after,
                        inputRisk=a, outputRisk=b, published=row['move'], publishedRisk=final,
                        inputValue=values.get(before), outputValue=values.get(after),
                        bestRecordedValue=max(values.values()) if values else None,
                        kingGuardChanged=king.get('changed'), currentWorlds=row['currentWorlds'],
                        sampleWorlds=n, fullRetainedCensus=n == row['currentWorlds'],
                        zeroToPositive=safe_to_risky, riskIncreased=increases,
                        terminalKingLoss=terminal_loss, source=row['source'])
                    changes.append(record)
                    if safe_to_risky and final is not None and final[1] > 0:
                        counts[f'{role}:{name}:zeroToPositiveStillPublished'] += 1
                        counts[f'{role}:{name}:zeroToPositiveTerminalLoss'] += terminal_loss
    OUTPUT.parent.mkdir(parents=True, exist_ok=False)
    result = dict(method='Complete archived-table census after independent closed-screen audit; no simulations',
        games=24, counts=dict(counts), changes=changes, endings=endings,
        inputHashes=provenance, scriptSha256=sha(Path(__file__)), newGames=0,
        causalStrengthClaim=False, alternativeWinsClaimed=0,
        limitations=['This failed expansion-statistics candidate differs from the current selected parent.',
            'Samples measure retained hypotheses, not a calibrated opponent posterior or guaranteed safety.',
            'A risky replacement may improve continuation value; immediate safety alone does not establish a superior policy.',
            'Only recorded actions and risk counts are compared. No alternate move or game was replayed.'])
    OUTPUT.write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(dict(output=str(OUTPUT.relative_to(ROOT)), counts=dict(counts)), indent=2))


if __name__ == '__main__':
    main()
