"""Engine-free descriptive coverage of refresh batches in closed safety games.

This reads player-private search telemetry only. It neither evaluates moves nor
infers strength from batch coverage, policy hashes, or iteration counts.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[2]


def read(path): return json.loads(Path(path).read_text())
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def canonical(action, fen):
    """Misty internally represents castling by king-to-own-rook coordinates."""
    fields = fen.split(); rows = fields[0].split('/')
    board = ''.join(''.join('-'*int(c) if c.isdigit() else c for c in row)
                    for row in reversed(rows))
    assert len(board) == 64
    side = fields[1]; home = 0 if side == 'w' else 56
    rank = '1' if side == 'w' else '8'
    king, rook = ('K', 'R') if side == 'w' else ('k', 'r')
    if board[home+4] == king and action[:2] == 'e'+rank:
        if action[2:] == 'a'+rank and board[home] == rook: return 'e'+rank+'c'+rank
        if action[2:] == 'h'+rank and board[home+7] == rook: return 'e'+rank+'g'+rank
    return action


def summarize(rows):
    attempted = [r for r in rows if r['attempted']]
    committed = [r for r in rows if r['committed']]
    published = [r for r in rows if r['published']]
    return dict(decisions=len(rows), emergencies=sum(r['emergency'] for r in rows),
        attempted=len(attempted), committed=len(committed), published=len(published),
        publishedWithChangedLeaves=sum(r['changedLeaves'] > 0 for r in published),
        publishedBatchesContainingFinalAction=sum(r['containsFinalAction'] for r in published),
        publishedBatchesContainingModeledCapture=sum(r['containsModeledCapture'] for r in published),
        canonicalizedCastlingKeys=sum(r['canonicalizedKeys'] for r in rows),
        refreshSeconds=sum(r['seconds'] for r in rows),
        medianRefreshSeconds=statistics.median(r['seconds'] for r in attempted) if attempted else None,
        medianPostRefreshIterations=statistics.median(r['resolvedIterations'] for r in published) if published else None,
        refusalReasons=dict(Counter(r['reason'] for r in rows if not r['published'])))


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True); args = parser.parse_args()
    plan = read(args.plan); out = ROOT/plan['output']; progress = read(out/'progress.json')
    records = []; grouped = {}; hashes = {}
    for game in progress['games']:
        label = f"{game['arm']}-{game['stage']}-{game['seed']}-{game['color']}"
        attempt = next(a for a in progress['attempts'] if a['label'] == label)
        assert attempt['status'] == 'completed' and attempt['returncode'] == 0
        folder = out/label/'game'; audit = read(folder/'audit.json')
        assert audit['passed'] and game['failure'] is None
        path = folder/f"{game['seed']}-{game['color']}-metrics.jsonl"
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        assert [r['ply'] for r in rows] == list(range(int(game['color'] == 'black'), game['plies'], 2))
        described = []
        for row in rows:
            q = row['tacticalRefresh']; selected = q.get('selectedActions', [])
            keys = {}
            for move in selected:
                versions = {canonical(move, fen) for fen in row['roots']}
                assert len(versions) == 1
                keys[move] = versions.pop()
            published = bool(q.get('refreshedPolicyPublished'))
            assert not published or q['committed'] and q['resolvedIterations'] >= 32
            described.append(dict(ply=row['ply'], finalAction=row['move'],
                emergency=row['source'] == 'emergency', attempted=q['attempted'], committed=q['committed'],
                published=published, changedLeaves=q['changedLeaves'],
                selectedActions=list(keys.values()), containsFinalAction=row['move'] in keys.values(),
                containsModeledCapture=any(q.get('selectedCaptureValues', {}).get(k, 0) > 0 for k in selected),
                canonicalizedKeys=sum(k != v for k, v in keys.items()),
                seconds=q.get('seconds', 0.), reason=q['reason'],
                resolvedIterations=q.get('resolvedIterations', 0)))
        records.append(dict(label=label, arm=game['arm'], stage=game['stage'],
            seed=game['seed'], color=game['color'], score=game['score'], **summarize(described)))
        grouped.setdefault(game['arm']+':'+game['stage'], []).extend(described)
        hashes[str(path.relative_to(ROOT))] = sha(path)
        hashes[str((folder/'audit.json').relative_to(ROOT))] = sha(folder/'audit.json')
    result = dict(checkedAt=datetime.now(timezone.utc).isoformat(),
        sourceProgressAt=progress['checkedAt'], closedGames=len(records), partial=progress['partial'],
        games=records, groups={key: summarize(rows) for key, rows in grouped.items()},
        evidenceHashes=hashes, analysisSourceSha256=sha(Path(__file__)), engineCalls=0,
        refereeBoardsRead=False, strengthEvidence=False,
        limitations=['The final action need not belong to the refreshed batch for comparison values to matter.',
            'Containing an action does not prove its refreshed leaf remained unexpanded until final readout.',
            'First-iteration eligibility and later policy/guard changes affect which action is finally selected.',
            'Publication and changed leaves establish activation, not causal benefit or general playing strength.',
            'These are correlated per-decision descriptive counts; games and clocks are not pooled into strength scores.'])
    with args.output.open('x') as stream: json.dump(result, stream, indent=2); stream.write('\n')
    print(json.dumps(dict(closedGames=len(records), groups=result['groups']), indent=2))


if __name__ == '__main__': main()
