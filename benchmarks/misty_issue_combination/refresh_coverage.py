"""Describe refresh coverage in an immutable closed-game audit; no engine calls."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[2]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def analyze(audit_path):
    audit = json.loads(audit_path.read_text())
    assert audit['passed'] and audit['closedGames'] == len(audit['games'])
    records = []
    for game in audit['games']:
        if game['arm'] not in ('b', 'ab'):
            continue
        suffix = f"/{game['arm']}-screen-{game['seed']}-{game['color']}/game/{game['seed']}-{game['color']}-metrics.jsonl"
        matches = [name for name in audit['evidenceHashes'] if name.endswith(suffix)]
        assert len(matches) == 1
        path = ROOT/matches[0]
        assert sha(path) == audit['evidenceHashes'][matches[0]]
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        assert len(rows) == game['candidate']['decisions']
        turns = []
        for row in rows:
            refresh = row.get('tacticalRefresh', {})
            selected = refresh.get('selectedActions', [])
            published = bool(refresh.get('refreshedPolicyPublished'))
            if published:
                assert refresh['committed'] and refresh['resolvedIterations'] >= refresh['requiredIterations']
            turns.append(dict(ply=row['ply'], move=row['move'], policyAction=row.get('policyAction'),
                source=row['source'], currentWorlds=row['currentWorlds'],
                published=published, committed=bool(refresh.get('committed')),
                selectedActions=selected, seconds=refresh.get('seconds', 0),
                reason=refresh.get('reason', 'not present'),
                policyActionRefreshed=(row['policyAction'] in selected if published and row.get('policyAction') else None),
                finalActionRefreshed=published and row['move'] in selected,
                guardChangedFinalAction=(row['policyAction'] != row['move'] if row.get('policyAction') else None),
                changedLeaves=refresh.get('changedLeaves', 0)))
        published = [r for r in turns if r['published']]
        seconds = [r['seconds'] for r in published]
        records.append(dict(arm=game['arm'], seed=game['seed'], color=game['color'], score=game['score'],
            decisions=len(turns), published=len(published),
            finalActionRefreshed=sum(r['finalActionRefreshed'] for r in published),
            recordedPolicyActions=sum(r['policyAction'] is not None for r in published),
            policyActionRefreshed=sum(r['policyActionRefreshed'] is True for r in published),
            medianPublishedBatchSeconds=statistics.median(seconds) if seconds else None,
            reasons=dict(Counter(r['reason'] for r in turns)), turns=turns,
            source=matches[0], sourceSha256=sha(path)))
    return dict(checkedAt=datetime.now(timezone.utc).isoformat(),
        audit=str(audit_path.relative_to(ROOT)), auditSha256=sha(audit_path),
        sourceSha256=sha(Path(__file__)), games=records, partial=audit['partial'],
        engineCalls=0, candidateChanged=False, strengthEvidence=False,
        limitations=[
            'This includes every closed B/AB game in the specified immutable audit.',
            'An unrefreshed final action is not itself a bug: lowering alternatives can legitimately change the policy.',
            'A different policy hash does not isolate the effect of refresh from later CFR iterations.',
            'Null policyAction telemetry is unavailable, not an unrefreshed action or a guard change.',
            'Coverage and timing describe execution, not causal strength or opponent exploitation.',
            'No referee board is read by this analysis.'])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--audit', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = analyze(args.audit.resolve())
    with args.output.open('x') as stream:
        json.dump(result, stream, indent=2)
        stream.write('\n')
    print(json.dumps([{k: v for k, v in game.items() if k not in ('turns', 'source', 'sourceSha256', 'reasons')}
                      for game in result['games']]))


if __name__ == '__main__':
    main()
