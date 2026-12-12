"""After sealing choices, count actual threats and where the private model saw them."""
from collections import Counter
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, sha
from benchmarks.strategic_options.register import write_new


def impacts(board, text, repetitions):
    hero=board.turn
    m=chess.Move.from_uci(text)
    assert m in fow_moves(board)
    after=board.copy(stack=False)
    after.push(m)
    counts=repetitions.copy()
    counts[position_key(after)]+=1
    end=outcome(after,counts)
    threat=after.is_attacked_by(hero,after.king(not hero))
    replies=fow_moves(after) if end is None else []
    counterchecks=0
    for move in replies:
        after.push(move)
        enemy_alive=not after.is_attacked_by(hero,after.king(not hero))
        counterchecks+=enemy_alive and after.is_attacked_by(not hero,after.king(hero))
        after.pop()
    return dict(move=text,givesCheck=threat,terminal=end,replyCount=len(replies),safeCounterchecks=counterchecks,
                piece=board.piece_at(m.from_square).symbol(),capture=board.is_capture(m))


def main():
    out=ROOT/'results/local-strategic-options-2026-11-17-v1'
    summary=read(out/'review.json')
    index={(r['game'],r['ply']) for r in summary['selected']}
    seen=set();cases=[];counts=Counter()
    for name,h in read(out/'sealed.json').items():
        assert sha(out/name)==h
        g=read(out/name);s=g['selected']
        if not s:continue
        key=g['game'],s['ply']
        if key not in index:continue
        assert key not in seen
        seen.add(key)
        side=g['seat']
        board=FowBoard()
        reps=Counter([position_key(board)])
        frames=read(ROOT/g['game']/'replay.json')['frames']
        for f in frames[1:s['ply']+1]:
            board.push_uci(f['move'])
            reps[position_key(board)]+=1
        assert board.turn==(side=='white') and observation(board,board.turn)==s['privateView']
        enemy_king=board.king(not board.turn)
        hidden=s['privateView'][enemy_king]=='?'
        info=s['info']
        normal=impacts(board,info['native'],reps)
        option=impacts(board,info['move'],reps)
        by={m:impacts(board,m,reps) for m in {info['attack'],info['escape']}}
        attack=option['move']==info['attack']
        root_king_squares=[FowBoard(f).king(not board.turn) for f in s['roots']]
        matched=sum(k==enemy_king for k in root_king_squares)
        cases.append(dict(game=g['game'],seed=g['seed'],side=side,ply=s['ply'],native=normal,selected=option,
                          kind='attack' if attack else 'evacuation', alternatives=by, enemyKing=chess.square_name(enemy_king),
                          enemyKingHidden=hidden,rootKingMatches=matched,roots=len(root_king_squares),
                          estimatedCheck=info['profiles'][option['move']][1]))
        counts['attacks']+=attack
        counts['attacksGiveCheck']+=attack and option['givesCheck']
        counts['attacksAddCheck']+=attack and option['givesCheck'] and not normal['givesCheck']
        counts['evacuations']+=not attack
        counts['evacuationsReduceCountercheckingReplies']+=not attack and option['safeCounterchecks']<normal['safeCounterchecks']
        counts['selectedNewImmediateLoss']+=bool(option['terminal'] and option['terminal'][1]=='King capturable' and not normal['terminal'])
        counts['actualEnemyKingNotSampled']+=not matched
        counts['actualEnemyKingHidden']+=hidden
    assert seen==index
    write_new(out/'closed-branches.json',dict(counts=counts,cases=cases,
        boundary='Both actions evaluated on the same already-reached true board after sealing. Counts are geometry and legal replies, not a prediction of what the opponent would choose or a game score.'))
    print(dict(counts))


if __name__=='__main__':
    with compute_slot('audit sealed strategic first moves against referee positions'):
        main()
