"""Passive review of every closed parallel game, including out-of-order completion."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_tactical_refresh.decision_review import decision
from benchmarks.misty_tactical_refresh.game_review import transaction
from benchmarks.misty_tactical_refresh.private_safety_review import material, slice_at, sha


def read(path):
    return json.loads(Path(path).read_text())


def review(plan):
    out = ROOT/plan['output']
    assert read(out/'protocol.json') == plan
    progress = read(out/'progress.json')
    # A failed attempt must remain visible; this reader is not a failure filter.
    assert not any(a['status'] == 'failed' for a in progress['attempts'])
    assert progress['games']
    keys=[(g['arm'],g['seed'],g['color']) for g in progress['games']]
    assert len(keys)==len(set(keys)), 'Duplicate closed game'
    scheduled=[g for g in plan['games'] if (g['arm'],g['seed'],g['color']) in set(keys)]
    assert len(scheduled)==len(keys), 'Unregistered game'
    records, evidence = [], {}
    for spec, game in zip(scheduled, progress['games'], strict=True):
        assert all(spec[k] == game[k] for k in ('arm', 'seed', 'color'))
        label = f"{game['arm']}-screen-{game['seed']}-{game['color']}"
        attempt = next(a for a in progress['attempts'] if a['label'] == label)
        execution = read(out/label/'execution.json')
        assert attempt['status'] == 'completed' and attempt['returncode'] == 0
        assert all(attempt[k] == v for k, v in execution.items())
        assert execution['peakProcessTreeRssBytes'] < 6*1024**3
        folder = out/label/'game'; stem = f"{game['seed']}-{game['color']}"
        summary = read(folder/'summary.json')['games']
        assert len(summary) == 1 and game['failure'] is None
        for key in ('seed', 'color', 'score', 'result', 'reason', 'failure', 'plies', 'seconds'):
            assert game[key] == summary[0][key]
        replay_path = folder/summary[0]['replay']; replay = read(replay_path)
        frames = replay['frames']; audit = read(folder/'audit.json')
        assert replay['result'] == game['result'] and replay['reason'] == game['reason']
        assert [f['ply'] for f in frames] == list(range(game['plies']+1))
        assert replay['timeControl'] == dict(baseSeconds=180., incrementSeconds=2.)
        score = .5 if game['result'] == '1/2-1/2' else float(
            game['result'] == ('1-0' if game['color'] == 'white' else '0-1'))
        assert score == game['score']
        assert audit['passed'] and audit['candidateForfeits'] == audit['opponentForfeits'] == 0
        sides = {}
        for name, suffix in [('candidate', '-metrics.jsonl'), ('parent', '-opponent-metrics.jsonl')]:
            path = folder/(stem+suffix)
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            side = game['color'] if name == 'candidate' else ('black' if game['color'] == 'white' else 'white')
            assert [r['ply'] for r in rows] == list(range(int(side == 'black'), game['plies'], 2))
            losses = []
            for row in rows:
                ply = row['ply']; assert row['move'] == frames[ply+1]['move']
                decision(row)
                if name == 'candidate':
                    if game['arm'] in ('b', 'ab'): transaction(row)
                    else: assert 'tacticalRefresh' not in row
                    if game['arm'] in ('a', 'ab'):
                        assert row['controlledGrowth'] == dict(enabled=True, expansionBudget=100,
                            softSelection=True, refineAtNodeCeiling=True, defaultChanged=False)
                    else: assert 'controlledGrowth' not in row
                else: assert 'tacticalRefresh' not in row and 'controlledGrowth' not in row
                if ply+2 < len(frames):
                    before = material(frames[ply]['board'], side)
                    after = material(frames[ply+2]['board'], side)
                    if after['balance'] <= before['balance']-3:
                        losses.append(dict(decision=slice_at(row, frames, side), before=before,
                            afterReply=after, opponentReply=frames[ply+2]['move'],
                            fourPlyMaterial=material(frames[min(ply+4, len(frames)-1)]['board'], side)))
            emergencies = sum(r['source'] == 'emergency' for r in rows)
            assert emergencies == audit['candidateEmergencyDecisions' if name == 'candidate' else 'opponentEmergencyDecisions']
            sides[name] = dict(side=side, decisions=len(rows), emergencies=emergencies,
                materialLossWindows=losses, finalDecision=slice_at(rows[-1], frames, side),
                finalMaterial=material(frames[-1]['board'], side),
                sources=dict(Counter(r['source'] for r in rows)))
            if name == 'candidate' and game['arm'] in ('b', 'ab'):
                sides[name]['refreshReasons'] = dict(Counter(r['tacticalRefresh']['reason'] for r in rows))
                sides[name]['publishedRefreshes'] = sum(bool(r['tacticalRefresh'].get('refreshedPolicyPublished')) for r in rows)
            evidence[str(path.relative_to(ROOT))] = sha(path)
        for path in (replay_path, folder/'audit.json', folder/'summary.json', out/label/'execution.json'):
            evidence[str(path.relative_to(ROOT))] = sha(path)
        records.append(dict(arm=game['arm'], seed=game['seed'], color=game['color'], score=score,
            plies=game['plies'], seconds=game['seconds'], reason=game['reason'], **sides))
    totals = {arm: dict(games=sum(g['arm'] == arm for g in records),
        points=sum(g['score'] for g in records if g['arm'] == arm)) for arm in plan['arms']}
    for arm, total in totals.items():
        assert all(progress['stages']['screen:'+arm][k] == v for k, v in total.items())
    return dict(passed=True, checkedAt=datetime.now(timezone.utc).isoformat(),
        sourceProgressAt=progress['checkedAt'], partial=len(records) < 72,
        closedGames=len(records), totals=totals, games=records, evidenceHashes=evidence,
        sourceSha256=sha(__file__), engineCalls=0, selected=None, defaultChanged=False,
        limits=['All ledger-closed games included; no selection or hypothesis changes from partial scores.',
            'Truth is used only after decisions for material and piece-placement root audits.',
            'Material windows overlap; root placement is not full-state equality or a probability.',
            'Terminal provenance receipts and paired screen selection require the separate complete-cohort review.'])


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True); a = p.parse_args()
    report = review(read(a.plan))
    with a.output.open('x') as stream: json.dump(report, stream, indent=2); stream.write('\n')
    print(json.dumps({k: report[k] for k in ('passed', 'partial', 'closedGames', 'totals', 'engineCalls')}))


if __name__ == '__main__': main()
