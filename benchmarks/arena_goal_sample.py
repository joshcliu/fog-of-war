"""Bounded public-only sample from a previously frozen leaderboard snapshot."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from benchmarks.arena_scout import PublicClient


def read(path): return json.loads(path.read_text())
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def save_once(path, value):
    with path.open('x') as stream:
        json.dump(value, stream, indent=2); stream.write('\n')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--directory', type=Path, required=True)
    args = parser.parse_args(); out = args.directory.resolve()
    assert out.is_relative_to(ROOT/'results')
    protocol_path = out/'collection-protocol.json'
    if not protocol_path.exists():
        leaderboard = read(out/'leaderboard.json')
        ordered = sorted((p for p in leaderboard['players'] if p['rating'] is not None
                          and p['activeVersion'] is not None), key=lambda p: -p['rating'])
        own = next(p for p in ordered if p['name'] == 'Fogitos')
        teams = ordered[:5] + ([] if own in ordered[:5] else [own])
        prior = sorted({p.stem for p in (ROOT/'results').glob('arena*/replays/*.json')})
        protocol = dict(registeredAt=datetime.now(timezone.utc).isoformat(),
            leaderboardSha256=sha(out/'leaderboard.json'), collectorSha256=sha(Path(__file__)),
            teams=[{k:p[k] for k in ('id','name','activeVersion','rating')} for p in teams],
            excludedCachedGameIds=prior, perColorPageLimit=12,
            selection='Newest uncached win and loss per exact team/version/color among the first12 returned completed games; no extra pages or replacement of missing cells.',
            maxMetadataRequests=12, maxSelectedTeamGameObservations=24,
            maxReplayRequests=24, maxDiagnosticRequests=24,
            rate='Sequential PublicClient, at least1.05seconds between request starts; bounded429/503 backoff.',
            strengthEstimate=False, engineCalls=0, privateCredentials=False)
        save_once(protocol_path, protocol)
    protocol = read(protocol_path)
    assert protocol['collectorSha256'] == sha(Path(__file__))
    assert protocol['leaderboardSha256'] == sha(out/'leaderboard.json')
    for name in ('pages', 'replays', 'diagnostics'): (out/name).mkdir(exist_ok=True)
    client = PublicClient(); selected=[]; cells=[]
    prior=set(protocol['excludedCachedGameIds'])
    for index, team in enumerate(protocol['teams']):
        for color in ('white','black'):
            page_path=out/'pages'/f'{index}-{color}.json'
            if not page_path.exists():
                page=client.get('/api/games', **{color:f"{team['name']} v{team['activeVersion']}",
                    'colors':'fixed','limit':protocol['perColorPageLimit'],'sort':'played','order':'desc'})
                save_once(page_path,page)
            page=read(page_path)
            assert len(page['games'])<=protocol['perColorPageLimit']
            for game in page['games']:
                assert game[color+'PlayerId']==team['id'] and game[color+'Version']==team['activeVersion']
            for label in ('win','loss'):
                target=('1-0' if color=='white' else '0-1')
                if label=='loss': target='0-1' if target=='1-0' else '1-0'
                chosen=next((g for g in page['games'] if g['id'] not in prior and g['result']==target),None)
                cell=dict(team=team['name'],teamId=team['id'],version=team['activeVersion'],color=color,outcome=label)
                cells.append({**cell,'id':chosen['id'] if chosen else None})
                if chosen: selected.append({**cell,'id':chosen['id'],'metadata':chosen})
            print(team['name'],color,'selected',sum(s['team']==team['name'] and s['color']==color for s in selected),flush=True)
    selection=dict(protocolSha256=sha(protocol_path),selected=selected,cells=cells,
        missingCells=[c for c in cells if c['id'] is None],descriptiveOnly=True)
    path=out/'replay-selection.json'
    if path.exists(): assert read(path)==selection
    else: save_once(path,selection)
    ids=sorted({s['id'] for s in selected})
    assert len(ids)<=24 and len(selected)<=24
    for gid in ids:
        for folder,suffix in [('replays',''),('diagnostics','/diagnostics')]:
            path=out/folder/(gid+'.json')
            if not path.exists():
                data=client.get('/api/games/'+gid+suffix)
                assert data.get('id',data.get('game'))==gid
                save_once(path,data)
        print('Cached',gid,flush=True)
    manifest=dict(completedAt=datetime.now(timezone.utc).isoformat(),
        selectedObservations=len(selected),distinctGames=len(ids),missingCells=selection['missingCells'],
        files={str(p.relative_to(ROOT)):sha(p) for p in sorted(out.rglob('*')) if p.is_file()},
        engineCalls=0,privateCredentials=False)
    save_once(out/'collection-complete.json',manifest)
    print(json.dumps({'distinctGames':len(ids),'observations':len(selected),'missingCells':len(selection['missingCells'])}))


if __name__=='__main__': main()
