"""Cache a bounded public scouting update, stratified by color and result.

Select up to two unseen games per win/loss/color cell from the current top four
active teams. This deliberately balanced sample cannot estimate win rates.
All network calls share PublicClient's sequential one-request-per-second pace.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil

from arena_scout import PublicClient


def save(path, value):
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, indent=2) + '\n')
    tmp.replace(path)


def collect(output, previous):
    output.mkdir(parents=True, exist_ok=True)
    client = PublicClient()
    previous = [p.resolve() for p in previous]
    previous_selections = [json.loads((p / 'selection.json').read_text()) for p in previous]
    seen = {g['id'] for m in previous_selections for s in m['samples'] for g in s['games']}
    cutoff = max(datetime.fromisoformat(m['retrievedAt']) for m in previous_selections)
    manifest_path = output / 'selection.json'
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
    else:
        leaderboard_path = output / 'leaderboard.json'
        if not leaderboard_path.exists():
            save(leaderboard_path, {'retrievedAt': datetime.now(timezone.utc).isoformat(),
                                   'data': client.get('/api/leaderboard')})
        snapshot = json.loads(leaderboard_path.read_text())
        teams = sorted((p for p in snapshot['data']['players'] if p['rating'] is not None
                        and p['activeVersion'] is not None), key=lambda p: -p['rating'])[:4]
        manifest = {'retrievedAt': snapshot['retrievedAt'], 'leaderboard': snapshot['data'],
                    'previous': [str(p) for p in previous], 'cutoff': cutoff.isoformat(),
                    'selectionRule': 'Current top four active teams; newest two unseen games '
                    'created after prior retrieval in each color/win-loss cell, from at most '
                    '12 results per cell; no pagination. Exact played versions. Outcome '
                    'stratification means sample win rates are not meaningful.',
                    'top': 4, 'perColor': 4, 'samples': [], 'queries': []}
        pages = output / 'pages'
        pages.mkdir(exist_ok=True)
        for rank, team in enumerate(teams, 1):
            for color in ('white', 'black'):
                selected = []
                for outcome in ('win', 'loss'):
                    result_color = color if outcome == 'win' else ('black' if color == 'white' else 'white')
                    query = {color: f"{team['name']} v{team['activeVersion']}",
                             'colors': 'fixed', 'outcome': result_color,
                             'limit': 12, 'sort': 'played', 'order': 'desc'}
                    page_path = pages / f'{rank}-{color}-{outcome}.json'
                    if not page_path.exists():
                        save(page_path, {'retrievedAt': datetime.now(timezone.utc).isoformat(),
                                         'query': query, 'data': client.get('/api/games', **query)})
                    page = json.loads(page_path.read_text())
                    if page['query'] != query:
                        raise ValueError('Cached query mismatch; use a fresh directory')
                    eligible = []
                    for game in page['data']['games']:
                        if (game[color + 'PlayerId'], game[color + 'Version']) != (team['id'], team['activeVersion']):
                            raise ValueError('Team/version mismatch')
                        if game['id'] not in seen and datetime.fromisoformat(game['createdAt']) > cutoff:
                            eligible.append(game)
                    chosen = eligible[:2]
                    selected.extend(chosen)
                    manifest['queries'].append({'page': str(page_path), 'team': team['name'],
                        'version': team['activeVersion'], 'color': color, 'outcome': outcome,
                        'selectedIds': [g['id'] for g in chosen], 'availableUnseen': len(eligible)})
                manifest['samples'].append({'team': team['name'], 'version': team['activeVersion'],
                                            'color': color, 'games': selected})
                print(team['name'], team['activeVersion'], color, len(selected), flush=True)
        save(manifest_path, manifest)

    cache = output / 'replays'
    cache.mkdir(exist_ok=True)
    ids = sorted({g['id'] for s in manifest['samples'] for g in s['games']})
    hashes = {}
    for gid in ids:
        target = cache / f'{gid}.json'
        if not target.exists():
            source = next((p / 'replays' / target.name for p in previous
                           if (p / 'replays' / target.name).exists()), None)
            if source:
                shutil.copyfile(source, target)
            else:
                replay = client.get('/api/games/' + gid)
                if replay['id'] != gid:
                    raise ValueError('Replay ID mismatch')
                save(target, replay)
        hashes[gid] = hashlib.sha256(target.read_bytes()).hexdigest()
    save(output / 'replay-hashes.json', hashes)
    print('Cached distinct new games:', len(ids), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--previous', required=True, type=Path, nargs='+')
    args = parser.parse_args()
    collect(args.output, args.previous)
