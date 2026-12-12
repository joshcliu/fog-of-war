"""Read-only, one-request-per-second survey of one frozen arena snapshot."""
import hashlib
import json
from pathlib import Path
import sys
import time
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.arena_scout import PublicClient

OUT = ROOT/'results/arena-fogitos-v3-monitor'
TEAM = 'be376c75a2334ec0b6e93a46d7e2a78a'

def main():
    client = PublicClient()
    page = json.loads((OUT/'survey-games-2026-11-05-page1.json').read_text())
    games = list(page['games'])
    summary = page['summary']
    index = 1
    while page['nextCursor']:
        index += 1
        path = OUT/f'survey-games-2026-11-05-page{index}.json'
        if path.exists():
            page = json.loads(path.read_text())
        else:
            page = client.get('/api/games', white='Fogitos v3', colors='any',
                limit=100, sort='played', order='desc', cursor=page['nextCursor'])
            path.write_text(json.dumps(page, indent=2)+'\n')
        games.extend(page['games'])
    assert len(games) == summary['total'] == len({g['id'] for g in games})
    for game in games:
        side = 'white' if game['whitePlayerId'] == TEAM else 'black'
        assert game[side+'PlayerId'] == TEAM and game[side+'Version'] == 3
    manifest = dict(retrievedAt=datetime.now(timezone.utc).isoformat(),
        scope='All completed Fogitos v3 games in the first cursor-fixed snapshot',
        summary=summary, games=games, files={})
    (OUT/'survey-selection-2026-11-05.json').write_text(json.dumps(manifest, indent=2)+'\n')
    for index, game in enumerate(games):
        gid = game['id']
        for kind, suffix in [('replays',''), ('diagnostics','/diagnostics')]:
            path = OUT/kind/(gid+'.json')
            path.parent.mkdir(exist_ok=True)
            if not path.exists():
                for attempt in range(3):
                    try:
                        data = client.get('/api/games/'+gid+suffix)
                        break
                    except (TimeoutError, ConnectionError) as error:
                        print(f'Read timeout {gid}{suffix}; preserving cache, attempt {attempt+1}/3', flush=True)
                        if attempt == 2:
                            raise
                        time.sleep(2)
                assert data.get('id',data.get('game')) == gid
                path.write_text(json.dumps(data, separators=(',',':'))+'\n')
            manifest['files'][str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
        if (index+1)%10 == 0:
            print(f'Cached replays + protocol reports: {index+1}/{len(games)}', flush=True)
    (OUT/'survey-selection-2026-11-05.json').write_text(json.dumps(manifest, indent=2)+'\n')
    print('Survey cache complete', flush=True)

if __name__ == '__main__':
    main()
