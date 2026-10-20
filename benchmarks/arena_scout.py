"""Cache a bounded, version-specific public arena sample; never requires a token.

Selection is newest N games per color for the top K currently rated teams.
The sample is descriptive, not randomized and not an estimate of opening value.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time
from urllib.parse import urlencode
from urllib.request import urlopen
from urllib.error import HTTPError

BASE = 'https://6s890.lids.mit.edu'


class PublicClient:
    def __init__(self):
        self.last = 0.

    def get(self, path, **query):
        url = BASE + path + ('?' + urlencode(query) if query else '')
        for attempt in range(5):
            time.sleep(max(0., 1.05 - (time.monotonic() - self.last)))
            self.last = time.monotonic()
            try:
                with urlopen(url, timeout=30) as response:
                    return json.load(response)
            except HTTPError as error:
                if error.code not in (429, 503) or attempt == 4:
                    raise
                time.sleep(max(2 ** attempt, float(error.headers.get('Retry-After', 0))))
        raise RuntimeError('Request retry budget exhausted')


def collect(output, top, per_color):
    output.mkdir(parents=True, exist_ok=True)
    client = PublicClient()
    manifest_path = output / 'selection.json'
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        if (manifest['top'], manifest['perColor']) != (top, per_color):
            raise ValueError('Use a new directory for a new selection')
    else:
        leaderboard = client.get('/api/leaderboard')
        teams = sorted((p for p in leaderboard['players'] if p['rating'] is not None
                        and p['activeVersion'] is not None), key=lambda p: -p['rating'])[:top]
        manifest = {'retrievedAt': datetime.now(timezone.utc).isoformat(),
                    'base': BASE, 'top': top, 'perColor': per_color,
                    'leaderboard': leaderboard, 'samples': []}
        for team in teams:
            for color in ('white', 'black'):
                page = client.get('/api/games', **{color: f"{team['name']} v{team['activeVersion']}",
                                  'colors': 'fixed', 'limit': per_color,
                                  'sort': 'played', 'order': 'desc'})
                for game in page['games']:
                    if game[color+'PlayerId'] != team['id'] or game[color+'Version'] != team['activeVersion']:
                        raise ValueError('Name substring search matched a different team/version')
                manifest['samples'].append({'team': team['name'], 'version': team['activeVersion'],
                                            'color': color, 'games': page['games'], 'summary': page['summary']})
                print(team['name'], color, len(page['games']), flush=True)
        manifest_path.write_text(json.dumps(manifest, indent=2) + '\n')
    ids = sorted({g['id'] for s in manifest['samples'] for g in s['games']})
    cache = output / 'replays'
    cache.mkdir(exist_ok=True)
    hashes = {}
    for i, game_id in enumerate(ids):
        path = cache / f'{game_id}.json'
        if not path.exists():
            replay = client.get('/api/games/' + game_id)
            if replay['id'] != game_id:
                raise ValueError('Replay ID mismatch')
            path.write_text(json.dumps(replay, separators=(',', ':')) + '\n')
        hashes[game_id] = hashlib.sha256(path.read_bytes()).hexdigest()
        if (i+1) % 10 == 0 or i+1 == len(ids):
            print(f'Replays {i+1}/{len(ids)}', flush=True)
    (output / 'replay-hashes.json').write_text(json.dumps(hashes, indent=2) + '\n')
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--top', type=int, default=4)
    parser.add_argument('--per-color', type=int, choices=range(1, 101), default=16)
    args = parser.parse_args()
    if args.top < 1:
        parser.error('--top must be positive')
    collect(args.output, args.top, args.per_color)
