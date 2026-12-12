"""Passive identity, rules, clock and private-view audit of public replays.

Referee truth is used only for validation here. This program exports no learner
features or labels, runs no engines and performs no network requests.
"""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import sys
from urllib.parse import urlparse

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]


def read(path):return json.loads(path.read_text())
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_game(replay):
    from referee import FowBoard,fow_moves,observation,position_key,outcome
    assert replay['rulesVersion']=='fow-v1'
    assert replay['result'] in ('1-0','0-1','1/2-1/2')
    frames=replay['frames'];assert frames and frames[0]['move'] is None
    tc=replay['timeControl'];base=tc['baseSeconds'];inc=tc['incrementSeconds']
    assert math.isfinite(base) and base>0 and math.isfinite(inc) and inc>=0
    assert frames[0]['clocks']==[base,base]
    board=FowBoard();repetitions=Counter({position_key(board):1});times=[]
    for ply,frame in enumerate(frames):
        assert frame['ply']==ply
        if ply:
            assert outcome(board,repetitions) is None,'Move after terminal position'
            move=board.parse_uci(frame['move']);assert move in fow_moves(board)
            board.push(move);repetitions[position_key(board)]+=1
            side=(ply-1)%2;before=frames[ply-1]['clocks'];after=frame['clocks']
            assert all(math.isfinite(x) and x>=0 for x in after)
            assert after[1-side]==before[1-side]
            charged=before[side]+inc-after[side]
            assert charged>=-2e-6,'Clock increased beyond increment'
            assert after[side]>0,'Accepted move with expired clock'
            times.append(max(0.,charged))
        assert frame['board']==''.join(board.piece_at(s).symbol() if board.piece_at(s) else '-' for s in range(64))
        for side,name in ((True,'white'),(False,'black')):
            assert frame[name]==observation(board,side),f'Private-view mismatch {name} at ply {ply}'
    terminal=outcome(board,repetitions)
    if terminal is not None:
        assert terminal==(replay['result'],replay['reason'])
        kind='natural'
    else:
        # Retain external failure/cap outcomes but never silently call them
        # natural game-value labels. Their detailed adjudication needs logs.
        assert replay['reason'] not in ('King capturable','Threefold repetition','50-move rule','No legal moves')
        kind='external-adjudication'
    return dict(plies=len(frames)-1,termination=kind,reason=replay['reason'],
                summedChargedSeconds=sum(times),maximumMoveSeconds=max(times,default=0.))


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--collection',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True);ap.add_argument('--partial',action='store_true')
    args=ap.parse_args();folder=args.collection;plan=read(folder/'plan.json')
    corpus=read(ROOT/'benchmarks/plans/sketch5-belief-value-corpus-2026-11-12-v2.json')
    sys.path.append(str(ROOT/corpus['payload']/'runtime/site-packages'))
    assert sha(folder/'leaderboard.json')==plan['leaderboardSha256']
    assert sha(ROOT/plan['collector'])==plan['collectorSha256']
    assert plan['bothTop20'] and plan['activeVersionsOnly']
    leaderboard=read(folder/'leaderboard.json')['players']
    # Snapshot is served in rank order; independently check descending ratings.
    rated=[p for p in leaderboard if p['rating'] is not None]
    assert leaderboard[:len(rated)]==rated  # Unrated entries follow ranked teams.
    assert all(a['rating']>=b['rating'] for a,b in zip(rated,rated[1:]))
    top={p['id']:p for p in leaderboard[:20]};teams={p['id']:p for p in plan['teams']}
    assert top.keys()==teams.keys()
    for identity in top:assert top[identity]['activeVersion']==teams[identity]['activeVersion']
    selected=read(folder/'selection.json')['games'];ids={g['id']:g for g in selected}
    assert len(ids)==len(selected)<=plan['maximumGames']
    for game in selected:
        for side in ('white','black'):
            assert game[side+'PlayerId'] in top
            assert game[side+'Version']==top[game[side+'PlayerId']]['activeVersion']
    paths=sorted((folder/'replays').glob('*.json'));assert {p.stem for p in paths}<=ids.keys()
    if not args.partial:assert len(paths)==len(ids) and (folder/'manifest.json').exists()
    requests=[json.loads(x) for x in (folder/'requests.jsonl').read_text().splitlines()]
    starts=[datetime.fromisoformat(x['at']).timestamp() for x in requests]
    intervals=[b-a for a,b in zip(starts,starts[1:])]
    assert all(x>=1.0 for x in intervals)
    for request in requests:
        url=urlparse(request['url']);assert url.scheme=='https' and url.netloc=='6s890.lids.mit.edu'
        if url.path!='/api/games':assert url.path.rsplit('/',1)[-1] in ids
    manifest={g['id']:g for g in read(folder/'manifest.json')['games']} if (folder/'manifest.json').exists() else {}
    games=[];errors=[]
    for path in paths:
        try:
            game=read(path);meta=ids[path.stem];assert game['id']==path.stem
            for side in ('white','black'):
                for suffix in ('PlayerId','Version'):assert game[side+suffix]==meta[side+suffix]
            digest=sha(path)
            if manifest:assert manifest[path.stem]['sha256']==digest
            games.append(dict(id=path.stem,sha256=digest,**verify_game(game)))
        except Exception as error:errors.append(dict(id=path.stem,error=repr(error)))
    report=dict(passed=not errors,partial=args.partial,collection=str(folder),selectedGames=len(ids),
        inspectedGames=len(paths),validGames=len(games),errors=errors,games=games,
        bothTop20=True,activeVersionsOnly=True,requestCount=len(requests),
        minimumRequestSpacingSeconds=min(intervals,default=None),
        plies=sum(g['plies'] for g in games),terminationCounts=dict(Counter(g['termination'] for g in games)),
        reasons=dict(Counter(g['reason'] for g in games)),
        planSha256=sha(folder/'plan.json'),selectionSha256=sha(folder/'selection.json'),
        refereeSha256=sha(ROOT/'vendor/mit-starter/referee.py'),reviewerSha256=sha(Path(__file__)),
        trainingLaunched=False,trainingDataExported=False)
    with args.output.open('x') as f:json.dump(report,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in report.items() if k!='games'},indent=2))
    if errors:raise SystemExit(1)


if __name__=='__main__':main()
