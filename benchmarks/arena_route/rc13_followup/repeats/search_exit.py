"""Identify a private, search-supported alternative and grade its tactical exposure after selection."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tarfile

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / 'vendor/mit-starter'))
import referee


def private_rule(view, action, policy, prior, white):
    def ours(c):
        return c.isalpha() and c.isupper()==white
    a=referee.chess.parse_square(action[:2])
    b=referee.chess.parse_square(action[2:4])
    if not ours(view[a]):
        raise ValueError('Own action origin missing from private board')
    quiet=view[a].lower()!='p' and not view[b].isalpha()
    if not quiet:
        prior.clear()
        return False,None
    repeated=prior[view,action]>0
    alt=policy['meanMove']
    choose=(repeated and policy['decisionSource']=='search' and (policy['pmax'] or 0)>0 and
            not policy['kingOverride'] and policy['lastMove']==action and
            (policy['meanShare'] or 0)>0 and alt!=action and alt and not prior[view,alt])
    prior[view,action]+=1
    return repeated,alt if choose else None


def find(game, rows, color):
    side=int(color=='black')
    frames=game['frames']
    plies=range(side,len(frames)-1,2)
    if len(rows)!=len(plies):
        return None,'turn count'
    for i,(ply,row) in enumerate(zip(plies,rows),1):
        if row['decision']!=i or row['move']!=frames[ply+1]['move'] or abs(row['bank']-frames[ply]['clocks'][side])>1.e-4:
            return None,f'turn {i} mismatch'
    prior=Counter()
    men=None
    first_repeat=None
    for ply,row in zip(plies,rows):
        view=frames[ply][color]
        count=sum(c.isalpha() and c.isupper()==(side==0) for c in view)
        if men is not None and count<men:
            prior.clear()
        men=count
        repeated,alt=private_rule(view,row['move'],row,prior,side==0)
        if first_repeat is None and repeated:
            first_repeat=ply
        if alt:
            return (first_repeat,dict(ply=ply,played=row['move'],alternative=alt,meanShare=row['meanShare'])),None
    return (first_repeat,None),None


def grade(game, decision, color):
    board=referee.FowBoard()
    keys=Counter({referee.position_key(board):1})
    for f in game['frames'][1:decision['ply']+1]:
        board.push(referee.chess.Move.from_uci(f['move']))
        keys[referee.position_key(board)]+=1
    frame=game['frames'][decision['ply']]
    if referee.make_frame(board,frame['clocks'],frame['move'])!=frame:
        raise ValueError('Decision board mismatches referee')
    menu=referee.fow_moves(board)
    lose='0-1' if color=='white' else '1-0'
    labels={}
    for arm in ('played','alternative'):
        m=referee.chess.Move.from_uci(decision[arm])
        if m not in menu:
            raise ValueError(('Illegal choice',arm,m.uci()))
        board.push(m)
        key=referee.position_key(board)
        keys[key]+=1
        result=referee.outcome(board,keys)
        labels[arm]=dict(kingLost=bool(result and result[0]==lose and result[1]=='King capturable'),
                         immediateDraw=bool(result and result[0]=='1/2-1/2'))
        keys[key]-=1
        board.pop()
    return labels


def main(telemetry, archives):
    policy={}
    with gzip.open(telemetry,'rt') as stream:
        for line in stream:
            study,slot,fields,rows=json.loads(line)
            if (study,slot) in policy:
                raise ValueError('Duplicate telemetry slot')
            policy[study,slot]=[dict(zip(fields,r)) for r in rows]
    cases={}
    counts=defaultdict(Counter)
    bycolor=defaultdict(lambda:defaultdict(Counter))
    excluded={}
    seen=set()
    for archive in archives:
        with tarfile.open(archive) as t:
            for member in t:
                if not member.isfile() or not member.name.endswith('.json.gz'):
                    continue
                path=Path(member.name)
                study=path.parts[0] if len(path.parts)>1 else 'attack-confirm-v10'
                if not study.startswith(('attack-confirm-', 'v11rc7-confirm-')):
                    continue
                slot=path.name.split('.')[0]
                key=(study,slot)
                if key in seen:
                    raise ValueError(('Duplicate replay slot',key))
                seen.add(key)
                panel=('A3-' if study.startswith('attack-') else 'RC7-')+study.rsplit('-',1)[1]
                color=slot.rsplit('-',1)[1]
                identifier='/'.join(key)
                if key not in policy:
                    excluded[identifier]='missing telemetry'
                    continue
                game=json.loads(gzip.decompress(t.extractfile(member).read()))
                selected,error=find(game,policy[key],color)
                if error:
                    excluded[identifier]=error
                    continue
                warn,decision=selected
                pts=.5 if game['result']=='1/2-1/2' else float((game['result']=='1-0')==(color=='white'))
                if game['result'] not in ('1-0','0-1','1/2-1/2'):
                    raise ValueError('Unfinished archived game')
                s=Counter(games=1,threefold=int(game['reason']=='Threefold repetition'),
                          warnings=int(warn is not None),exits=int(decision is not None))
                if decision is not None:
                    labels=grade(game,decision,color)
                    s.update(dict(threefoldReached=s['threefold'],wins=int(pts==1),draws=int(pts==.5),
                                  losses=int(pts==0),additionalWinsCeiling=int(pts!=1),additionalPointsCeiling=1-pts))
                    for arm,label in labels.items():
                        for k,v in label.items():
                            s[arm+'_'+k]+=int(v)
                    cases[identifier]=dict(**decision,labels=labels,firstRepeatPly=warn,actualPoints=pts,
                                           ending=game['reason'],remainingPlies=len(game['frames'])-1-decision['ply'])
                counts[panel].update(s)
                bycolor[panel][color].update(s)
    if len(seen)!=745:
        raise ValueError(('Unexpected archive count',len(seen)))
    primary=counts['A3-v10']
    n_pairs=len({k.split('/')[-1].split('-')[1] for k in cases if k.startswith('attack-confirm-v10/')})
    def safe(panels):
        return sum(counts[p]['alternative_kingLost']-counts[p]['played_kingLost'] for p in panels)<=0
    advance=(primary['exits']>=16 and primary['threefoldReached']>=8 and n_pairs>=6 and safe(['A3-v10'])
             and safe(['A3-v9','A3-v8']) and safe(['RC7-v10','RC7-v9','RC7-v8']))
    return dict(advance=advance,counts=counts,byColor=bycolor,primaryPairs=n_pairs,quarantine=excluded,cases=cases,
                inputHashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [telemetry,*archives]})


if __name__=='__main__':
    print(json.dumps(main(Path(sys.argv[1]),list(map(Path,sys.argv[2:]))),indent=2))
