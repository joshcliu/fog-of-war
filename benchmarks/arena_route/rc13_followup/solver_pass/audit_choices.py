"""Grade the already registered final versus average policy on authentic A3 decision traces."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tarfile

ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/'vendor/mit-starter'))
import referee

STUDIES={f'attack-confirm-v{n}' for n in (8,9,10)}


def census(telemetry, archives):
    digest={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [telemetry,*archives]}
    old=json.loads(gzip.decompress((ROOT/'results/arena-route/rc13-private-escape-20261130-v1/decision.json.gz').read_bytes()))['inputs']
    if any(old[p.name]!=digest[p.name] for p in archives):
        raise ValueError('Unexpected replay archive')
    policy={}
    with gzip.open(telemetry,'rt') as stream:
        for line in stream:
            study,slot,fields,rows=json.loads(line)
            if study not in STUDIES or not slot.startswith('A3-'):continue
            if (study,slot) in policy:raise ValueError('Duplicate telemetry')
            policy[study,slot]=[dict(zip(fields,r)) for r in rows]
    counts=defaultdict(Counter)
    excluded={}
    seen=set()
    changes=[]
    for archive in archives:
        with tarfile.open(archive) as tar:
            for member in tar:
                path=Path(member.name)
                study=path.parts[0] if len(path.parts)>1 else 'attack-confirm-v10'
                if study not in STUDIES or not member.isfile() or not path.name.startswith('A3-') or not path.name.endswith('.json.gz'): continue
                slot=path.name.split('.')[0]
                key=study,slot
                name='/'.join(key)
                if key in seen: raise ValueError(('Duplicate replay',key))
                seen.add(key)
                game=json.loads(gzip.decompress(tar.extractfile(member).read()))
                color=slot.rsplit('-',1)[1]
                side=int(color=='black')
                frames=game['frames']
                plies=range(side,len(frames)-1,2)
                rows=policy.get(key,[])
                if len(plies)!=len(rows) or any(r['decision']!=i or r['move']!=frames[p+1]['move'] or
                    abs(r['bank']-frames[p]['clocks'][side])>1.e-4 for i,(p,r) in enumerate(zip(plies,rows),1)):
                    excluded[name]='telemetry does not match recorded move sequence or bank'
                    continue
                board=referee.FowBoard()
                keys=Counter()
                stats=counts[study]
                result=game['result']
                if result not in ('1-0','0-1','1/2-1/2'):raise ValueError(('incomplete',name))
                nonwin=result!=('1-0' if side==0 else '0-1')
                had_change=False
                for p,frame in enumerate(frames[:-1]):
                    keys[referee.position_key(board)]+=1
                    played=referee.chess.Move.from_uci(frames[p+1]['move'])
                    if p%2==side:
                        r=rows[p//2]
                        stats['turns']+=1
                        mean=r['meanMove']
                        ordinary=(r['decisionSource']=='search' and (r['pmax'] or 0)>0 and not r['kingOverride'] and r['lastMove']==r['move'])
                        if ordinary:stats['ordinaryLastPlayed']+=1
                        if ordinary and mean and mean!='-' and mean!=r['move']:
                            if referee.make_frame(board,frame['clocks'],frame['move'])!=frame:
                                raise ValueError(('private observation mismatch',name,p))
                            legal=referee.fow_moves(board)
                            alternative=referee.chess.Move.from_uci(mean)
                            if played not in legal:raise ValueError(('illegal original',name,p))
                            if alternative in legal:
                                unsafe=[]
                                for move in (played,alternative):
                                    board.push(move)
                                    pos=referee.position_key(board)
                                    keys[pos]+=1
                                    outcome=referee.outcome(board,keys)
                                    unsafe.append(bool(outcome and outcome[1]=='King capturable' and outcome[0]==('1-0' if side else '0-1')))
                                    keys[pos]-=1
                                    board.pop()
                                had_change=True
                                stats['legalDisagreements']+=1
                                stats['move1to10' if r['decision']<=10 else 'move11to30' if r['decision']<=30 else 'move31plus']+=1
                                if unsafe[0]!=unsafe[1]:
                                    effect='removed' if unsafe[0] else 'introduced'
                                    stats[effect]+=1
                                    changes.append(dict(study=study,slot=slot,ownTurn=r['decision'],played=r['move'],mean=mean,
                                                        meanShare=r['meanShare'],effect=effect,bank=r['bank'],privateView=frame[color]))
                            else:stats['illegalAverageExcluded']+=1
                    board.push(played)
                stats.update(games=1,disagreeGames=int(had_change),originalNonwinsWithDisagreement=int(had_change and nonwin))
    if len(seen)!=400:raise ValueError(('archive incomplete',len(seen)))
    net={s:c['removed']-c['introduced'] for s,c in counts.items()}
    return dict(archiveSlots=len(seen),inputs=digest,counts=counts,excluded=excluded,changes=changes,net=net,
                qualifiesForForks=net['attack-confirm-v10']>=3 and net['attack-confirm-v9']>0)


if __name__=='__main__':
    dest,telemetry,*archives=map(Path,sys.argv[1:])
    data=census(telemetry,archives)
    with dest.open('xb') as f:
        f.write(gzip.compress(json.dumps(data,separators=(',',':')).encode(),mtime=0))
    print(json.dumps({k:data[k] for k in ('counts','excluded','net','qualifiesForForks')}))
