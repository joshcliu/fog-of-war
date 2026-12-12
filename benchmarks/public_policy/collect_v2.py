"""Public replay collection: both teams must be in a frozen top-20 snapshot.

Version2 adds bounded transient-timeout retries and a cross-collection lock.
The original collector and failed output remain immutable.

This downloads data only. It does not train, execute bots, or contact private
endpoints. Cached pages keep a fixed API cursor snapshot across resumptions.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import random
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT=Path(__file__).resolve().parents[2]
BASE='https://6s890.lids.mit.edu'


def now():return datetime.now(timezone.utc).isoformat()
def read(path):return json.loads(path.read_text())
def sha(raw):return hashlib.sha256(raw).hexdigest()
def save(path,value):
    with path.open('x') as handle:json.dump(value,handle,indent=2);handle.write('\n')


class Client:
    def __init__(self,out):self.last=0.;self.out=out
    def get(self,path,**query):
        assert path=='/api/games' or re.fullmatch(r'/api/games/[A-Za-z0-9_-]{1,64}',path)
        url=BASE+path+('?' + urlencode(query) if query else '')
        for attempt in range(5):
            time.sleep(max(0.,1.05-(time.monotonic()-self.last)));self.last=time.monotonic()
            record=dict(at=now(),url=url,attempt=attempt+1)
            try:
                request=Request(url,headers={'User-Agent':'Fogitos-public-research/1.0'})
                with urlopen(request,timeout=30) as response:
                    raw=response.read();record.update(status=response.status,bytes=len(raw),sha256=sha(raw))
                json.loads(raw);return raw
            except HTTPError as error:
                record.update(status=error.code,error=str(error))
                if error.code not in (429,502,503,504) or attempt==4:raise
                time.sleep(max(2**attempt+random.SystemRandom().random(),float(error.headers.get('Retry-After',0))))
            except (URLError, TimeoutError) as error:
                record.update(error=repr(error),networkTimeout=True)
                reason=error.reason if isinstance(error,URLError) else error
                if not isinstance(reason,TimeoutError) or attempt==4:raise
                time.sleep(2**attempt)
            finally:
                record['seconds']=time.monotonic()-self.last
                with (self.out/'requests.jsonl').open('a') as handle:handle.write(json.dumps(record)+'\n')
        raise RuntimeError('Bounded retry budget exhausted')


def eligible(game,teams):
    return all(game.get(side+'PlayerId') in teams and
               game.get(side+'Version')==teams[game[side+'PlayerId']]['activeVersion']
               for side in ('white','black'))


def validate(replay,metadata,teams):
    assert eligible(metadata,teams) and eligible(replay,teams)
    assert replay['id']==metadata['id']
    for side in ('white','black'):
        for suffix in ('PlayerId','Version'):assert replay[side+suffix]==metadata[side+suffix]
    assert replay['result'] in ('1-0','0-1','1/2-1/2') and replay['frames']
    assert [f['ply'] for f in replay['frames']]==list(range(len(replay['frames'])))
    for frame in replay['frames']:
        assert all(len(frame[key])==64 for key in ('board','white','black'))
        assert set(frame['board'])<=set('-PNBRQKpnbrqk')
        assert all(set(frame[s])<=set('?-PNBRQKpnbrqk') for s in ('white','black'))


def collect(out):
    plan=read(out/'plan.json');assert plan['bothTop20'] and plan['activeVersionsOnly']
    assert sha(Path(__file__).read_bytes())==plan['collectorSha256']
    leaderboard_raw=(out/'leaderboard.json').read_bytes();assert sha(leaderboard_raw)==plan['leaderboardSha256']
    teams={x['id']:x for x in plan['teams']};assert len(teams)==20
    ranked=sorted((x for x in json.loads(leaderboard_raw)['players'] if isinstance(x.get('rating'),(int,float))),key=lambda x:-x['rating'])[:20]
    assert [(x['id'],x['activeVersion'])for x in plan['teams']]==[(x['id'],x['activeVersion'])for x in ranked]
    client=Client(out);pages=out/'pages';pages.mkdir(exist_ok=True);replays=out/'replays';replays.mkdir(exist_ok=True)
    began=time.monotonic();stage='selecting';downloaded=0;reused=0
    def progress(**extra):
        value=dict(status=stage,pid=os.getpid(),at=now(),seconds=time.monotonic()-began,
                   downloaded=downloaded,reused=reused,**extra)
        temporary=out/'progress.tmp';temporary.write_text(json.dumps(value));temporary.replace(out/'progress.json')
    try:
        selection=out/'selection.json'
        if not selection.exists():
            selected={};cursor=None;scanned=0;page_count=0
            for i in range(plan['maximumPages']):
                query=dict(sort='played',order='desc',limit=100,colors='fixed')
                if cursor is not None:query['cursor']=cursor
                page_path=pages/f'{i:04d}.json';request_path=pages/f'{i:04d}-query.json'
                if page_path.exists():assert read(request_path)==query
                else:
                    raw=client.get('/api/games',**query)
                    if request_path.exists():assert read(request_path)==query
                    else:save(request_path,query)
                    with page_path.open('xb') as handle:handle.write(raw)
                page=read(page_path);assert page['sort']=='played' and page['order']=='desc'
                page_count+=1;scanned+=len(page['games'])
                for game in page['games']:
                    if eligible(game,teams) and len(selected)<plan['maximumGames']:
                        assert re.fullmatch(r'[A-Za-z0-9_-]{1,64}',game['id'])
                        selected[game['id']]=game
                progress(scanned=scanned,eligible=len(selected),pages=page_count)
                if len(selected)>=plan['maximumGames'] or page['nextCursor'] is None:break
                assert page['nextCursor']!=cursor;cursor=page['nextCursor']
            save(selection,dict(selectedAt=now(),games=list(selected.values()),metadataScanned=scanned,
                                pages=page_count,rankSnapshotAt=plan['rankSnapshotAt'],selectionUsesOutcomes=False))
        selected=read(selection)['games'];assert all(eligible(g,teams) for g in selected)
        assert len({g['id'] for g in selected})==len(selected)<=plan['maximumGames']
        # Outcome-independent cache reuse. Historical aliases cannot override
        # played team/version checks against the frozen selection.
        cache={}
        for name in plan['cacheRoots']:
            for path in (ROOT/name).glob('*.json'):cache.setdefault(path.stem,path)
        stage='downloading';manifest=[];reasons=Counter();perspectives=Counter()
        for index,metadata in enumerate(selected):
            identity=metadata['id'];path=replays/(identity+'.json');source='existing'
            if path.exists():raw=path.read_bytes()
            elif identity in cache:
                raw=cache[identity].read_bytes();source=str(cache[identity].relative_to(ROOT));reused+=1
            else:
                # Both-rank/version assertion happens BEFORE any replay request.
                assert eligible(metadata,teams)
                raw=client.get('/api/games/'+identity);source=BASE+'/api/games/'+identity;downloaded+=1
            replay=json.loads(raw);validate(replay,metadata,teams)
            if not path.exists():
                with path.open('xb') as handle:handle.write(raw)
            reasons[replay['reason']]+=1
            for side in ('white','black'):perspectives[(replay[side+'PlayerId'],side)]+=1
            manifest.append(dict(id=identity,path=str(path.relative_to(ROOT)),sha256=sha(raw),bytes=len(raw),
                source=source,plies=len(replay['frames'])-1,reason=replay['reason'],rulesVersion=replay.get('rulesVersion'),
                whitePlayerId=replay['whitePlayerId'],blackPlayerId=replay['blackPlayerId'],
                whiteVersion=replay['whiteVersion'],blackVersion=replay['blackVersion']))
            progress(completed=index+1,selected=len(selected))
        assert sha(Path(__file__).read_bytes())==plan['collectorSha256']
        save(out/'manifest.json',dict(completedAt=now(),planSha256=sha((out/'plan.json').read_bytes()),
            selectionSha256=sha(selection.read_bytes()),games=manifest,reasons=dict(reasons),
            perspectives=[dict(team=team,side=side,games=n) for (team,side),n in sorted(perspectives.items())],
            publicOnly=True,bothTop20=True,activeVersionsOnly=True,privateLogsDownloaded=False,
            trainingLaunched=False,fullyRulesAudited=False))
        stage='completed';progress(completed=len(manifest),selected=len(selected))
        print(json.dumps(dict(games=len(manifest),downloaded=downloaded,reused=reused,reasons=dict(reasons)),indent=2))
    except BaseException as error:
        stage='failed';progress(error=repr(error));raise


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    out=args.output.resolve();assert out.is_relative_to(ROOT/'data')
    with (ROOT/'data/.public-replay-collection.lock').open('a+') as global_lock, (out/'.collection.lock').open('a+') as handle:
        fcntl.flock(global_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
        assert not (out/'manifest.json').exists(),'Completed collection must not be rerun'
        collect(out)


if __name__=='__main__':main()
