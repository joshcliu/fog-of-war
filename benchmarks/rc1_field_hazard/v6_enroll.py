"""Enroll eligible v6 arena replays under immutable public rank and version snapshots."""
import fcntl
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import sys
import time
from urllib.request import Request,urlopen
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.public_policy.collect_v2 import BASE,Client,eligible,read,save,validate
PLAN=ROOT/'benchmarks/plans/prospective-v6-field-2026-11-19.json'
OUT=ROOT/'data/public-top20-prospective-fogitos-v6-2026-11-19'
def sha(b):return hashlib.sha256(b).hexdigest()
def instant(s):return datetime.fromisoformat(s.replace('Z','+00:00'))

def run():
    plan=read(PLAN)
    with (ROOT/'data/.public-replay-collection.lock').open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        out=OUT
        entries=out/'entries';replays=out/'replays'
        entries.mkdir(parents=True,exist_ok=True);replays.mkdir(exist_ok=True)
        known={p.stem for p in entries.glob('*.json')}
        stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        snap=out/'snapshots'/stamp;snap.mkdir(parents=True)
        with urlopen(Request(BASE+'/api/leaderboard',headers={'User-Agent':'Fogitos-public-research/1.0'}),timeout=30) as response:
            raw=response.read()
        (snap/'standings.json').write_bytes(raw)
        standings=json.loads(raw)['players'];rank={e['id']:i for i,e in enumerate(standings,1)}
        teams={e['id']:e for e in standings[:20]}; focal=next(t for t in standings if t['name']==plan['team'])
        client=Client(snap);client.last=time.monotonic()
        games={}; counts={}
        for side in ('white','black'):
            rawpage=client.get('/api/games',**{side:'Fogitos v6','colors':'fixed','sort':'played','order':'desc','limit':100})
            (snap/(side+'.json')).write_bytes(rawpage);page=json.loads(rawpage)
            counts[side]=dict(completedInWindow=len(page['games']),more=bool(page['nextCursor']),summary=page.get('summary'))
            for g in page['games']:
                assert g[side+'PlayerId']==focal['id'] and g[side+'Version']==6 and g['id'] not in games
                assert g['result'] in ('1-0','0-1','1/2-1/2') and instant(g['createdAt'])>=instant(plan['createdAfter'])
                games[g['id']]=(side,g)
        new=[]
        for side,g in sorted(games.values(),key=lambda v:(instant(v[1]['createdAt']),v[1]['id'])):
            ident=g['id']
            if ident in known or len(known)>=plan['maxGames'] or not eligible(g,teams):continue
            dest=replays/(ident+'.json')
            existing=dest if dest.exists() else next((p for p in sorted((ROOT/'data').glob('public-top20-*/replays/'+ident+'.json')) if p!=dest),None)
            content=existing.read_bytes() if existing else client.get('/api/games/'+ident)
            replay=json.loads(content);validate(replay,g,teams)
            assert g['result']==replay['result'] and g['reason']==replay['reason'] and len(replay['frames'])==g['plies']+1
            if not dest.exists():
                with dest.open('xb') as f:f.write(content)
            save(entries/(ident+'.json'),dict(id=ident,side=side,result=g['result'],reason=g['reason'],path=str(dest.relative_to(ROOT)),
                sha256=sha(content),snapshot=str((snap/'standings.json').relative_to(ROOT)),standingsSha256=sha(raw),
                seats=[{'id':g[s+'PlayerId'],'version':g[s+'Version'],'rank':rank[g[s+'PlayerId']]} for s in ('white','black')],protocolSha256=sha(PLAN.read_bytes())))
            known.add(ident);new.append(ident)
        save(snap/'summary.json',dict(focalRank=rank[focal['id']],elo=focal['rating'],active=focal['activeVersion'],counts=counts,
            enrolled=len(known),new=new,topFiveCutoff=standings[4]['rating'],snapshotTime=stamp,collectorSha256=sha(Path(__file__).read_bytes())))
        print(json.dumps(dict(snapshot=str(snap.relative_to(ROOT)),rank=rank[focal['id']],games=len(games),eligible=len(known),new=len(new))))
if __name__=='__main__':run()
