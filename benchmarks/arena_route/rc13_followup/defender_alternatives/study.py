"""Census and independent course-referee verification of every reported witness."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[4]/'vendor/mit-starter'))
import referee


def check_witness(board, counts, frames, j, record, side):
    def play(b, reps, uci):
        move=referee.chess.Move.from_uci(uci)
        if move not in referee.fow_moves(b):raise ValueError(('Illegal witness',uci))
        b.push(move)
        reps[referee.position_key(b)]+=1
        return referee.outcome(b,reps)
    def actions(b):
        return {m.uci() for m in referee.fow_moves(b)}
    original=board.copy(stack=False); shadow=board.copy(stack=False)
    left=counts.copy();right=counts.copy()
    actual=[frames[j-1]['move'],frames[j]['move'],record['proposal']]
    parallel=[record['altered'],frames[j]['move'],record['proposal']]
    if actual[0]==parallel[0]:raise ValueError('Identical shadow')
    for a,b in zip(actual,parallel):
        if play(original,left,a) or play(shadow,right,b):raise ValueError('Early terminal witness')
        if referee.observation(original,not side)!=referee.observation(shadow,not side):
            raise ValueError('Distinguishable defender history')
        if original.turn!=side and actions(original)!=actions(shadow):raise ValueError('Distinguishable menus')
    if not original.is_attacked_by(side,original.king(not side)) or shadow.is_attacked_by(side,shadow.king(not side)):
        raise ValueError('Attack status mismatch')
    lost=play(original,left,record['reply']); safe=play(shadow,right,record['reply'])
    if not lost or lost[1]!='King capturable' or lost[0]!=('1-0' if side else '0-1') or safe:
        raise ValueError('Actual/shadow continuation mismatch')


def run(probe,table,paths,out):
    games={};archives={}
    with tempfile.TemporaryFile(mode='w+t') as events, tempfile.TemporaryFile(mode='w+t') as raw:
        for path in paths:
            archives[path.name]=hashlib.sha256(path.read_bytes()).hexdigest()
            with tarfile.open(path) as tar:
                for entry in tar:
                    if not entry.isfile() or not entry.name.endswith('.json.gz'):continue
                    member=Path(entry.name)
                    arm,pair,color=member.name.split('.')[0].split('-')
                    opp='v10' if len(member.parts)==1 else member.parts[0].split('-')[-1]
                    name=f'{arm}/{opp}/{pair}/{color}'
                    if name in games or color not in ('white','black') or opp not in ('v10','v9','v8'):
                        raise ValueError(name)
                    g=json.loads(gzip.decompress(tar.extractfile(entry).read()))
                    if g['timeControl']!={'baseSeconds':180,'incrementSeconds':2} or g['reason'] not in (
                        'King capturable','Threefold repetition','50-move rule','Move limit reached','No legal moves'):
                        raise ValueError(('Unclean archive',name))
                    frames=g['frames'];side=color=='white'
                    score=.5 if g['result']=='1/2-1/2' else float(g['result']==('1-0' if side else '0-1'))
                    games[name]=dict(arm=arm,opponent=opp,side=side,score=score,frames=frames,turns=[],witnesses=[])
                    print(name,int(side),file=events)
                    for i,f in enumerate(frames):
                        if f['ply']!=i:raise ValueError('History discontinuity')
                        print(f['white'],f['black'],frames[i+1]['move'] if i+1<len(frames) else 'FINAL',file=events)
                    print('END',file=events)
        if Counter((g['arm'],g['opponent']) for g in games.values())!={
                (arm,opp):(200 if opp=='v10' else 100) for arm in ('A3','rc12') for opp in ('v10','v9','v8')}:
            raise ValueError('Incomplete release field')
        events.seek(0);subprocess.run([probe,table],stdin=events,stdout=raw,check=True);raw.seek(0)
        for line in raw:
            kind,name,j,*data=line.split()
            if kind=='W':
                alt,new,reply,p,same=data
                games[name]['witnesses'].append(dict(ply=int(j),altered=alt,proposal=new,reply=reply,
                                                    replyProbability=float(p),played=bool(int(same))))
            elif kind=='T':games[name]['turns'].append([int(j),*map(int,data)])
            else:raise ValueError('Unknown probe row')
    sums=defaultdict(Counter)
    for name,g in games.items():
        s=sums[g['arm']+'-'+g['opponent']]
        frames=g.pop('frames'); turns=g['turns']; witnesses=g['witnesses'];side=g['side']
        required=[j for j in range(len(frames)-1) if (j%2==0)==side and 11<=j//2+1<=60]
        if [t[0] for t in turns]!=required:raise ValueError(('Missing decision',name))
        byply=defaultdict(list)
        for w in witnesses:byply[w['ply']].append(w)
        if any(len(byply[t[0]])!=t[-1] for t in turns):raise ValueError(('Unverified action',name))
        if witnesses:
            board=referee.FowBoard();counts=Counter({referee.position_key(board):1})
            for p in range(max(byply)-1):
                for w in byply.get(p+2,[]):
                    check_witness(board,counts,frames,p+2,w,side)
                board.push_uci(frames[p+1]['move']);counts[referee.position_key(board)]+=1
        missed=[j for j,ws in byply.items() if ws and not any(w['played'] for w in ws)]
        g['missed']=missed
        s['games']+=1;s['nonwins']+=g['score']<1;s['decisions']+=len(turns)
        s['turnsWithShadow']+=sum(t[1]>0 for t in turns);s['proposals']+=sum(t[2] for t in turns)
        s['directAttacks']+=sum(t[3] for t in turns);s['ambiguousAttacks']+=sum(t[4] for t in turns)
        s['qualifiedAttacks']+=len(witnesses);s['gamesWithMissed']+=bool(missed)
        s['nonwinsWithMissed']+=bool(missed) and g['score']<1
        s['turnsWithMissed']+=len(missed);s['playedQualifying']+=sum(w['played'] for w in witnesses)
    passed=all(c['nonwinsWithMissed']>=(20 if grp=='A3-v10' else 15) if grp.endswith('v10')
               else c['nonwinsWithMissed']>=.1*c['nonwins'] for grp,c in sums.items())
    report=dict(passed=passed,summary=sums,archives=archives,games=games,
                probe=hashlib.sha256(probe.read_bytes()).hexdigest(),table=hashlib.sha256(table.read_bytes()).hexdigest())
    with out.open('xb') as file:file.write(gzip.compress(json.dumps(report,separators=(',',':')).encode(),mtime=0))
    print(json.dumps(dict(passed=passed,summary=sums)))


if __name__=='__main__':
    program,table,*archives,output=map(Path,sys.argv[1:])
    run(program,table,archives,output)
