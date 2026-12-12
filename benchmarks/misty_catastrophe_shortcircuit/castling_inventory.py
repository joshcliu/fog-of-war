"""Inventory recorded castling opportunities; no rule execution or decisions.

Uses all 24 closed, independently reviewed Linux screen games, both players.
The existing independent native king table identifies private legal actions and
their recorded risk. This does not reconstruct either optional guard's sample.
"""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT/'results/sketch5-catastrophe-shortcircuit-2026-11-06-v1'
REVIEW = ROOT/'results/sketch5-catastrophe-shortcut-cohort-review-2026-11-06-v1/audit.json'
OUTPUT = BASE/'castling-guard-inventory-2026-11-06.json'


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run():
    assert not OUTPUT.exists(), 'Never overwrite a completed inventory'
    assert read(REVIEW)['passed'] is True
    games = [g for g in read(BASE/'games.json') if g['seed'] >= 71470101]
    assert len(games) == 24 and not any(g['failure'] for g in games)
    totals = {role:Counter() for role in ('candidate', 'parent')}
    events = []
    hashes = {str(REVIEW.relative_to(ROOT)):sha(REVIEW)}
    for game in games:
        key = f"{game['seed']}-{game['color']}"
        folder = BASE/('screen-'+key)/'game'
        replay_path = folder/game['replay']
        frames = read(replay_path)['frames']
        hashes[str(replay_path.relative_to(ROOT))] = sha(replay_path)
        for role in ('candidate', 'parent'):
            side = game['color'] if role == 'candidate' else (
                'black' if game['color'] == 'white' else 'white')
            home, piece = (4, 'K') if side == 'white' else (60, 'k')
            rank = '1' if side == 'white' else '8'
            castles = {'e'+rank+'c'+rank, 'e'+rank+'g'+rank}
            metrics_path = folder/(key+('-metrics.jsonl' if role == 'candidate' else '-opponent-metrics.jsonl'))
            hashes[str(metrics_path.relative_to(ROOT))] = sha(metrics_path)
            rows = [json.loads(line) for line in metrics_path.read_text().splitlines()]
            totals[role]['decisions'] += len(rows)
            for row in rows:
                frame = frames[row['ply']]
                if frame[side][home] != piece:
                    continue  # A queen/rook moving e1-g1 is not a castle.
                king = row.get('kingGuard') or {}
                options = {m:count for m,count in king.get('counts', {}).items() if m in castles}
                mentions = [g for g in row['guards'] if g['input'] in castles or g['output'] in castles]
                played = row['move'] in castles
                if not options and not mentions and not played:
                    continue
                totals[role]['decisionsWithRecordedCastle'] += 1
                totals[role]['publishedCastles'] += int(played)
                totals[role]['optionalGuardCastleMentions'] += len(mentions)
                totals[role]['positiveIndependentRiskOptions'] += sum(c[1] > 0 for c in options.values())
                totals[role]['publishedPositiveRiskCastles'] += int(played and options.get(row['move'], [0,0])[1] > 0)
                events.append(dict(game=key, role=role, side=side, candidateScore=game['score'],
                    ply=row['ply'], move=row['move'], privateObservation=frame[side],
                    source=row['source'], currentWorlds=row['currentWorlds'],
                    enumerationComplete=row['enumerationComplete'], truncated=row['truncated'],
                    optionalGuards=row['guards'], castleGuardMentions=mentions,
                    kingGuard=king, castleOptions=options, publishedCastle=played,
                    savedRoots=row['roots']))
    sources = ['engine_v2.py', 'rules.py', 'cfr/gt_cfr.py']
    source_root = ROOT/'.build/misty-macos-descendant-diagnostic-v1/source/src/fow_chess'
    return dict(checkedAt=datetime.now(timezone.utc).isoformat(), diagnosticOnly=True,
        games=24, playerStreams=48, strengthEvidence=False, newGames=0, newDecisions=0,
        inputHashes=hashes, scriptSha256=sha(Path(__file__)),
        inspectedSourceHashes={str((source_root/n).relative_to(ROOT)):sha(source_root/n) for n in sources},
        totals={role:dict(counts) for role,counts in totals.items()}, events=events,
        selection='All24 completed Linux shortcut screen games, both players, all recorded castle options/guard mentions/published castles with a private home king.',
        limitations=['No attack calculation, new rules test, engine or bot execution.',
            'Native king table and optional material guards use different samples.',
            'Recorded positive king risk does not prove the earlier optional guard excluded those worlds.',
            'A castle option need not have been picked or inspected by the optional guard.',
            'This is prevalence and source review, not a counterfactual rescue or causal strength result.'])


if __name__ == '__main__':
    result = run()
    OUTPUT.write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(dict(output=str(OUTPUT.relative_to(ROOT)), totals=result['totals'],
                          events=len(result['events'])), indent=2))
