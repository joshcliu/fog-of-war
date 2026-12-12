"""Summarize saved private decisions and post-decision truth coverage.

Read-only data analysis: no engine, move simulation, or counterfactual score.
Enemy truth is used only to label whether the archived roots contained the
recorded piece placement. All decision features come from private observations
and the original telemetry. Refuses to overwrite an existing report.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path


def placement(fen):
    ranks = []
    for rank in fen.split()[0].split('/'):
        expanded = ''.join('-' * int(c) if c.isdigit() else c for c in rank)
        if len(expanded) != 8:
            raise ValueError('Invalid archived FEN rank')
        ranks.append(expanded)
    if len(ranks) != 8:
        raise ValueError('Invalid archived FEN board')
    return ''.join(reversed(ranks))


def summarize(root, report_path):
    if report_path.exists():
        raise FileExistsError(report_path)
    hashes = {}

    def read(path, lines=False):
        raw = path.read_bytes()
        hashes[str(path)] = hashlib.sha256(raw).hexdigest()
        return [json.loads(s) for s in raw.splitlines()] if lines else json.loads(raw)

    summary = read(root / 'screen-summary.json')
    games = []
    for game in summary['games']:
        seed, color = game['seed'], game['color']
        directory = root / f'matches/screen-{seed}-{color}/game'
        replay_path = directory / f'{seed}-{color}.json'
        replay = read(replay_path)
        rows = read(directory / f'{seed}-{color}-metrics.jsonl', lines=True)
        frames = replay['frames']
        own = set('PNBRQK' if color == 'white' else 'pnbrqk')
        decisions = []
        for row in rows:
            ply = row['ply']
            before, after = frames[ply], frames[ply + 1]
            if row['move'] != after['move'] or (ply % 2 == 0) != (color == 'white'):
                raise ValueError('Telemetry/replay alignment failure')
            inventory = Counter(c.upper() for c in before[color] if c in own)
            visible_enemy = Counter(c.upper() for c in before[color]
                                    if c.isalpha() and c not in own)
            guard = row.get('kingGuard') or {}
            n = guard.get('worlds', 0)
            counts = guard.get('counts', {})
            values = guard.get('values', {})
            complete = guard.get('completed', False)
            supported = {m: c for m, c in counts.items() if c[0] == n and n > 0}
            all_supported = bool(counts) and len(supported) == len(counts)
            safe = [m for m, c in supported.items() if c[1] == 0]
            roots = [placement(fen) for fen in row['roots']]
            truth_matches = [i for i, board in enumerate(roots) if board == before['board']]
            decision = dict(ply=ply, move=row['move'], source=row['source'],
                ownPieces=dict(inventory), visibleEnemyPieces=dict(visible_enemy),
                ownMaterial=sum(inventory[p] * v for p, v in
                                [('P', 1), ('N', 3), ('B', 3), ('R', 5), ('Q', 9)]),
                compatibleBoards=row['currentWorlds'], inputWorlds=row['inputWorlds'],
                coverage=row['snapshot']['coverage'], enumerationComplete=row['enumerationComplete'],
                rootCount=len(roots), truthPlacementRootIndices=truth_matches,
                kingTableComplete=complete, kingTableWorlds=n,
                allLegalActionsSupported=all_supported, zeroRiskActions=safe,
                allActionsSampledUnsafe=complete and all_supported and not safe,
                chosenRisk=counts.get(row['move']), chosenValue=values.get(row['move']),
                maximumValue=max(values.values()) if values else None,
                treeNodes=row['treeNodes'], iterations=row['iterations'],
                decisionSeconds=row['decisionSeconds'], budgetSeconds=row['budgetSeconds'],
                guardIncomplete=row['guardIncomplete'])
            decisions.append(decision)
        games.append(dict(seed=seed, color=color, score=game['score'], plies=game['plies'],
            replay=str(replay_path), decisions=decisions,
            firstAllUnsafe=next((d['ply'] for d in decisions if d['allActionsSampledUnsafe']), None),
            firstEmergency=next((d['ply'] for d in decisions if d['source'] == 'emergency'), None)))
    report = dict(createdAt=datetime.now(timezone.utc).isoformat(), source=str(root),
        method='All archived screen decisions; no new bot execution or counterfactual game.',
        limits=['A zero sampled risk is not certain safety.',
                'Root placement membership ignores hidden state such as castling rights.',
                'Own material drops do not measure net trades or prove a tactical error.',
                'First unsafe decision can be transient; not a causal turning point.'],
        inputHashes=hashes, games=games)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open('x') as target:
        json.dump(report, target, indent=2)
        target.write('\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    report = summarize(args.source, args.report)
    print(json.dumps([dict(seed=g['seed'], color=g['color'], score=g['score'],
                           firstAllUnsafe=g['firstAllUnsafe'], firstEmergency=g['firstEmergency'])
                      for g in report['games']]))
