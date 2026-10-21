"""Lightweight clock, visibility, and endgame descriptors of cached public games."""
import argparse
import json
from pathlib import Path
from statistics import median


def describe(directory):
    manifest = json.loads((directory / 'selection.json').read_text())
    games = {gid: json.loads((directory / 'replays' / f'{gid}.json').read_text())
             for gid in {g['id'] for s in manifest['samples'] for g in s['games']}}
    per_game = {}
    for gid, game in games.items():
        frames = game['frames']
        sides = {}
        for color, index in [('white', 0), ('black', 1)]:
            turns = [(before, after) for before, after in zip(frames, frames[1:])
                     if before['ply'] % 2 == index]
            seconds = [before['clocks'][index] + game['timeControl']['incrementSeconds']
                       - after['clocks'][index] for before, after in turns]
            sides[color] = {
                'moves': len(turns), 'medianSeconds': median(seconds) if seconds else None,
                'maxSeconds': max(seconds, default=None),
                'minimumClockBeforeDecision': min((b['clocks'][index] for b, a in turns), default=None),
                'lastTenSeconds': seconds[-10:],
                'finalClock': frames[-1]['clocks'][index],
                'visibleBeforeOwnMoves': [64 - b[color].count('?') for b, a in turns],
            }
        loser = 'black' if game['result'] == '1-0' else 'white' if game['result'] == '0-1' else None
        pawn_only = next((f['ply'] for f in frames if all(c in '-pPkK' for c in f['board'])), None)
        per_game[gid] = {'players': sides, 'pawnOnlyFromPly': pawn_only, 'plies': len(frames)-1,
                        'loser': loser, 'unchangedLastOpponentObservation':
                        frames[-3][loser] == frames[-2][loser] if loser and len(frames) >= 3 else None}
    rows = []
    for sample in manifest['samples']:
        color = sample['color']
        own = [per_game[g['id']]['players'][color] for g in sample['games']]
        vis = [v for p in own for v in p['visibleBeforeOwnMoves'][:10]]
        medians = [p['medianSeconds'] for p in own if p['medianSeconds'] is not None]
        minimum_clocks = [p['minimumClockBeforeDecision'] for p in own
                          if p['minimumClockBeforeDecision'] is not None]
        rows.append({'team': sample['team'], 'version': sample['version'], 'color': color,
                     'games': len(own), 'medianOfGameMedianSeconds': median(medians) if medians else None,
                     'minimumClockBeforeDecision': min(minimum_clocks, default=None),
                     'meanVisibleFirstTen': sum(vis)/len(vis) if vis else None,
                     'gameIds': [g['id'] for g in sample['games']]})
    report = {'samples': rows, 'games': per_game,
              'unchangedLastOpponentObservations': sum(g['unchangedLastOpponentObservation'] is True
                                                        for g in per_game.values()),
              'limits': 'Outcome-stratified convenience sample. Clock differences include all charged '
                        'decision work, not isolated search. No conversion or win-rate inference.'}
    (directory/'scout-metrics.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps({'samples': rows, 'unchangedLastOpponentObservations':
                      report['unchangedLastOpponentObservations']}, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    describe(parser.parse_args().directory)
