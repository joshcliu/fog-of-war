"""Audit each game's first recorded loss of a piece and first private alternative."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tarfile

from exchange import PrivateView, VALUE, can_restore, chess, forecast_grade, margin, played, referee


def frame_margins(frames, white):
    def net(board):
        return sum((1 if c.isupper()==white else -1)*VALUE[chess.PIECE_SYMBOLS.index(c.lower())]
                   for c in board if c.isalpha())
    return [net(f['board']) for f in frames]


def adjudicate(game, slot, rows):
    color = slot.split('-')[-1]
    white = color=='white'
    frames = game['frames']
    own = range(int(not white), len(frames)-1, 2)
    if game[color]!='A3':
        raise ValueError(('wrong candidate', slot))
    if len(own)!=len(rows) or any(r['decision']!=i or r['move']!=frames[p+1]['move'] or
            abs(r['bank']-frames[p]['clocks'][int(not white)])>.0001
            for i,(p,r) in enumerate(zip(own,rows),1)):
        return dict(excluded='private trace/replay alignment')
    if game['result'] not in ('1-0','0-1','1/2-1/2'):
        raise ValueError(('ungraded result',slot))
    outcome=('draw' if game['result']=='1/2-1/2' else 'win' if white==(game['result']=='1-0') else 'loss')
    balance=frame_margins(frames,white)
    board=referee.FowBoard()
    seen=Counter([referee.position_key(board)])
    totals=Counter()
    concession=switch=None
    for ply,frame in enumerate(frames[:-1]):
        us=board.turn
        move=chess.Move.from_uci(frames[ply+1]['move'])
        if ply!=frame['ply'] or not board.is_pseudo_legal(move):
            raise ValueError(('illegal move or ply',slot,ply))
        if us==white:
            if referee.observation(board,white)!=frame[color]:
                raise ValueError(('private view mismatch',slot,ply))
            view=PrivateView(frame[color],white)
            warnings=view.warnings(move)
            occ=totals
            occ['positions']+=1
            occ['warned']+=bool(warnings)
            r=rows[ply//2]
            if (not switch and warnings and r['decisionSource']=='search' and not r['kingOverride']
                    and (r['pmax'] or 0)>0 and r['lastMove']==move.uci()
                    and r['meanMove'] and r['meanMove']!=move.uci() and (r['meanShare'] or 0)>0):
                alternative=chess.Move.from_uci(r['meanMove'])
                if alternative not in referee.fow_moves(board):
                    raise ValueError(('alternative not on legal menu',slot,ply,alternative))
                if not view.warnings(alternative):
                    switch=dict(turn=r['decision'], original=move.uci(), alternative=alternative.uci(),
                                view=frame[color],meanShare=r['meanShare'],warning=warnings,
                                originalGrade=forecast_grade(board,seen,move),
                                alternativeGrade=forecast_grade(board,seen,alternative))
            if ply+2<len(frames):
                reply=chess.Move.from_uci(frames[ply+2]['move'])
                victim=frames[ply+1]['board'][reply.to_square]
                took=victim.lower() in ('n','b','r','q') and victim.isupper()==white
                occ['tookWarnedCapture']+=reply.uci() in warnings
                if took and ply+3==len(frames):
                    occ['unobservedResponseAfterPieceCapture']+=1
                if took and ply+3<len(frames) and balance[ply+3]-balance[ply]<=-3:
                    occ['uncompensatedEvents']+=1
                    occ['warnedActualConcession']+=reply.uci() in warnings
                    if not concession:
                        if referee.observation(board,not white)!=frame['black' if white else 'white']:
                            raise ValueError(('opposing view mismatch',slot,ply))
                        grades={m.uci():forecast_grade(board,seen,m) for m in referee.fow_moves(board)}
                        with played(board,seen,move), played(board,seen,reply):
                            recovery=can_restore(board,seen,white,balance[ply]-2)
                        concession=dict(turn=r['decision'],original=move.uci(),enemyCapture=reply.uci(),
                                capturer=frame[color][reply.from_square],view=frame[color],warning=warnings,
                                response=frames[ply+3]['move'],startingMargin=balance[ply],
                                net=balance[ply+3]-balance[ply],recoverableAfterActualReply=recovery,
                                persists=balance[ply+5]-balance[ply]<=-3 if ply+5<len(frames) else None,
                                originalGrade=grades[move.uci()],certifiedAlternatives=[
                                    uci for uci,g in grades.items() if uci!=move.uci() and g['clears']],
                                grades=grades)
        board.push(move)
        key=referee.position_key(board)
        seen[key]+=1
        if seen[key]>=3 and ply+1<len(frames)-1:
            raise ValueError(('continued after repetition',slot,ply))
    ending=referee.outcome(board,seen)
    if ending!=(game['result'],game['reason']) and not (ending is None and game['reason']=='Move limit reached'):
        raise ValueError(('terminal mismatch',slot,ending))
    return dict(outcome=outcome, totals=totals, firstConcession=concession, firstSwitch=switch)


def summarize(records):
    stats=Counter()
    for _,r in records.items():
        if 'excluded' in r:
            stats['quarantined']+=1
            continue
        stats['games']+=1
        stats.update(r['totals'])
        if (e:=r['firstConcession']):
            stats['withConcession']+=1
            warned=e['enemyCapture'] in e['warning']
            stats['firstWarned']+=warned
            stats['firstCapturerHidden']+=e['capturer']=='?'
            stats['firstRecoverableOnNextMove']+=e['recoverableAfterActualReply']
            stats['firstStillDownTwoPliesLater']+=e['persists'] is True
            stats['firstFollowUpCensored']+=e['persists'] is None
            if not e['originalGrade']['clears'] and e['certifiedAlternatives']:
                stats['avoidable']+=1
                if r['outcome']!='win':
                    stats['avoidableNonwins']+=1
                    stats['avoidableNonwinsUnwarned']+=not warned
                    stats['avoidableNonwinsAttackerDark']+=e['capturer']=='?'
        if (e:=r['firstSwitch']):
            stats['switches']+=1
            stats['switchNonwins']+=r['outcome']!='win'
            a,b=e['originalGrade'],e['alternativeGrade']
            stats['tacticalGains']+=b['clears'] and not a['clears']
            stats['tacticalCosts']+=a['clears'] and not b['clears']
            stats['kingLossesAdded']+=b['hangsKing'] and not a['hangsKing']
            stats['kingLossesRemoved']+=a['hangsKing'] and not b['hangsKing']
    return stats


def census(telemetry, archives):
    policy={}
    with gzip.open(telemetry,'rt') as f:
        for line in f:
            study,slot,fields,rows=json.loads(line)
            if not study.startswith('attack-confirm-') or not slot.startswith('A3-'):
                continue
            key=(study.split('-')[-1],slot)
            if key in policy:raise ValueError(('duplicate',key))
            policy[key]=[dict(zip(fields,row)) for row in rows]
    samples=defaultdict(dict)
    for path in archives:
        with tarfile.open(path) as tar:
            for obj in tar:
                f=Path(obj.name)
                if not obj.isfile() or not f.name.startswith('A3-') or not f.name.endswith('.json.gz'):continue
                op=f.parts[0].split('-')[-1] if len(f.parts)>1 else 'v10'
                slot=f.name.split('.')[0]
                if slot in samples[op]:raise ValueError(('duplicate',slot))
                samples[op][slot]=adjudicate(json.loads(gzip.decompress(tar.extractfile(obj).read())),
                                              slot,policy[op,slot])
    if {(op,k) for op,g in samples.items() for k in g}!=set(policy) or len(policy)!=400:
        raise ValueError('incomplete field archive')
    stats={k:summarize(v) for k,v in samples.items()}
    t=stats['v10']
    gates=dict(privateFork=(t['switchNonwins']>=12 and t['tacticalGains']-t['tacticalCosts']>=5
                      and all(c['tacticalGains']>=c['tacticalCosts'] and c['kingLossesAdded']==0 for c in stats.values())),
               hiddenSearch=(t['avoidableNonwins']>=15 and 2*t['avoidableNonwinsUnwarned']>t['avoidableNonwins']))
    return dict(stats=stats,gates=gates,games=samples)


if __name__=='__main__':
    telemetry,archive1,archive2,out=map(Path,sys.argv[1:])
    data=census(telemetry,[archive1,archive2])
    files=[telemetry,archive1,archive2,Path(__file__),Path(__file__).with_name('exchange.py'),
           Path(__file__).with_name('protocol.json')]
    data['sha256']={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
    with out.open('xb') as f:f.write(gzip.compress(json.dumps(data,separators=(',',':')).encode(),mtime=0))
    print(json.dumps({k:data[k] for k in ('stats','gates')}))
