"""Recount postfork moves and clocks directly from paired referee replays."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'vendor/mit-starter'))
import referee


def read(path):
    if path.suffix == '.gz':
        with gzip.open(path, 'rt') as f:
            return json.load(f)
    return json.loads(path.read_text())


def audit(out):
    plan=read(out/'protocol.json')
    pairs=[]
    totals={k:Counter() for k in ('clocked','deep')}
    for seed in plan['seeds']:
        folder=out/'pairs'/str(seed)
        fork=read(folder/'fork.json')
        original=read(Path(plan['previous'])/'origins'/str(seed)/'fork.json')
        assert all(fork[k]==original[k] for k in ('clocks','fen','ply','focal'))
        assert sorted(fork['modes'])==[1,2]
        row=read(folder/'score.json')
        seat=int(fork['focal']=='black')
        branches={}; traces={}
        for arm in totals:
            g=read(folder/(arm+'.json.gz'));end=g['outcome']
            score={'1-0':1-seat,'0-1':seat,'1/2-1/2':.5}[end['result']]
            pub=next(a for a in row['arms'] if a['arm']==arm)
            assert (score,end['reason'],end['failedSide']) == (pub['points'],pub['reason'],pub['failedSide'])
            # The referee alone reconstructs the actual boards for this retrospective audit.
            board=referee.FowBoard();reps=Counter({referee.position_key(board):1})
            for i,t in enumerate(g['trace']):
                move=referee.chess.Move.from_uci(t['move'])
                assert t['ply']==i and move in referee.fow_moves(board)
                if i==fork['ply']:assert board.fen()==fork['fen']
                frame=g['frames'][i]
                assert all(frame[color]==referee.observation(board,color=='white') for color in ('white','black'))
                board.push(move);reps[referee.position_key(board)]+=1
            terminal=referee.outcome(board,reps)
            if end['failedSide'] is None:assert terminal==(end['result'],end['reason'])
            else:assert terminal is None and (end['failedSide']=='white')==board.turn
            if end['reason']=='Time forfeit':assert g['endClocks'][int(not board.turn)]==0
            bank=fork['clocks'];own=[]
            for i,t in enumerate(g['trace'][fork['ply']:],start=fork['ply']):
                j=int(t['side']=='black');f=g['frames'][i+1]
                assert t['ply']==i and t['move']==f['move']
                assert bank[j]+2-f['clocks'][j]>=-2e-6 and f['clocks'][j]>=0
                assert abs(bank[1-j]-f['clocks'][1-j])<2e-6
                bank=f['clocks']
                if j!=seat:continue
                own.append(t)
                assert (t['clockQueue']==0)==(t['clockPolicy']=='full')
                assert (t['clockPolicy']=='privateFallback')==(t['positions']==0)
                assert t['clockPolicy']!='witnesses' or 0<t['positions']<=256
                assert not t['deepFound'] or (t['deepAttempt'] and t['deepFound']<=32)
                assert not t['deepSearched'] or (t['deepFound'] and t['clockPolicy']=='witnesses')
                assert not t['deepAttempt'] or (arm=='deep' and t['clockBank']>=10)
            traces[arm]=g['trace'][fork['ply']:]
            c=Counter(t['clockPolicy'] for t in own)
            fallback=c['privateFallback'];assert fallback==pub['fallback'] and len(own)==pub['turns']
            hit=[(t['ply'],t['move'],t['deepFound']) for t in own if t['deepSearched']]
            tally=totals[arm]
            tally.update(c);tally['points']+=score;tally['turns']+=len(own)
            tally['attempts']+=sum(t['deepAttempt'] for t in own)
            tally['attemptGames']+=any(t['deepAttempt'] for t in own)
            tally['found']+=sum(t['deepFound']>0 for t in own)
            tally['searched']+=len(hit);tally['searchedGames']+=bool(hit)
            tally['seconds']+=sum(t['deepSeconds'] for t in own)
            if end['failedSide']==fork['focal']:tally[end['reason']]+=1
            last=own[-1] if own else {}
            if score==0 and end['reason']=='King capturable':
                tally['king losses ending on '+last.get('clockPolicy','no focal turn')]+=1
            safe_replies=None
            if end['reason']=='King capturable' and score==0 and own:
                prior=board.copy();prior.pop()
                safe_replies=[]
                for m in referee.fow_moves(prior):
                    after=prior.copy(stack=False);after.push(m)
                    king=after.king(seat==0)
                    if king is not None and not after.is_attacked_by(after.turn,king):
                        safe_replies.append(m.uci())
                tally['king losses with immediate escape on true board']+=bool(safe_replies)
            if last:
                before=g['frames'][last['ply']]
                king=board.king(seat==0)
                threats=[] if king is None else [referee.chess.square_name(s) for s in board.attackers(seat!=0,king)]
                visible=[s for s in threats if before[fork['focal']][referee.chess.parse_square(s)]!='?']
            else:threats=[];visible=[]
            branches[arm]=dict(trueBoardSafeMovesOnFinalLoss=safe_replies,threatsAtEnd=threats,visibleBeforeFinalFocalMove=visible,points=score,fallback=fallback,turns=len(own),use=hit,
                               result=end,last=[last.get(k) for k in ('ply','move','clockPolicy')],
                               bank=g['endClocks'][seat])
        first=None;active_on_shared_prefix=False
        for a,b in zip(traces['clocked'],traces['deep']):
            assert a['ply']==b['ply'] and a['side']==b['side']
            active_on_shared_prefix |= bool(b.get('deepAttempt'))
            if a['move']!=b['move']:
                first=dict(ply=b['ply'],side=b['side'],baseline=a['move'],candidate=b['move'],
                           baselinePolicy=a.get('clockPolicy'),candidatePolicy=b.get('clockPolicy'),
                           deepFound=b.get('deepFound'),deepSearched=b.get('deepSearched'))
                break
        pairs.append(dict(seed=seed,ply=fork['ply'],focal=fork['focal'],firstDivergence=first,
                          activatedByDivergence=active_on_shared_prefix,**branches))
    assert len(pairs)==32 and len(set(r['seed'] for r in pairs))==32
    by_fallback={};transitions=Counter()
    for r in pairs:
        a,b=r['clocked'],r['deep'];diff=b['fallback']-a['fallback']
        name='fewer' if diff<0 else 'more' if diff>0 else 'same'
        by_fallback.setdefault(name,Counter()).update(dict(pairs=1,gain=b['points']-a['points']))
        transitions[f"{a['points']} to {b['points']}"]+=1
    def rate(rs,arm):
        return sum(r[arm]['fallback'] for r in rs)/sum(r[arm]['turns'] for r in rs)
    rng=random.Random(528142);boots=[]
    for _ in range(10000):
        sample=rng.choices(pairs,k=len(pairs));boots.append(rate(sample,'deep')-rate(sample,'clocked'))
    boots.sort()
    return dict(totals=totals,transitions=transitions,byFallbackCount=by_fallback,
                fallbackFraction={a:rate(pairs,a) for a in totals},pairedFallbackDifference95=[boots[249],boots[9749]],pairs=pairs)


if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
