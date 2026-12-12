import json,gzip,glob,sys,collections,statistics as st
sys.path.insert(0,'src')
import chess
from referee import FowBoard, fow_moves, observation
C=collections.Counter(); per_game=[]; by_phase=collections.Counter(); first=[]
def unseen_checks(board):
    """Legal moves that leave the enemy king attacked with no attacker visible to the defender and our own king safe."""
    me=board.turn; out=[]
    for mv in fow_moves(board):
        board.push(mv)
        mine=board.king(me); theirs=board.king(not me)
        ok=False
        if mine is not None and theirs is not None and not board.is_attacked_by(not me,mine):
            att=list(board.attackers(me,theirs))
            if att:
                view=observation(board,not me)
                ok=not any(view[s]!='?' for s in att)
        board.pop()
        if ok: out.append(mv)
    return out
games=0
for run in sys.argv[1:]:
    for rowf in sorted(glob.glob(f'{run}/games/off-*.row.json'))+sorted(glob.glob(f'{run}/games/flat1-*.row.json'))+sorted(glob.glob(f'{run}/games/cap1-*.row.json')):
        if games>=90: break
        row=json.load(open(rowf)); replay=json.load(gzip.open(rowf[:-9]+'.json.gz','rt'))
        moves=[f['move'] for f in replay['frames'][1:]]
        b=FowBoard(); games+=1
        counts={True:0,False:0}; firsts={True:None,False:None}; played={True:0,False:0}
        for ply,u in enumerate(moves):
            me=b.turn; av=unseen_checks(b)
            if av:
                counts[me]+=1
                if firsts[me] is None: firsts[me]=ply//2+1
                by_phase[min(ply//20,4)]+=1
                if chess.Move.from_uci(u) in av: played[me]+=1
            by_phase[('turns',min(ply//20,4))]+=1
            b.push(b.parse_uci(u))
        for s in (True,False):
            per_game.append(counts[s]); C['turns available']+=counts[s]; C['played']+=played[s]
            if firsts[s]: first.append(firsts[s])
print('plain v7 vs v7 games analysed:',games,'(both seats)')
print(f"turns per game with a real unseen king attack available: mean {st.mean(per_game):.2f}, median {st.median(per_game)}, share of seats with none {100*sum(x==0 for x in per_game)/len(per_game):.0f}%")
print(f"taken when available: {100*C['played']/max(C['turns available'],1):.0f}%  -> delivered per game {C['played']/len(per_game):.2f}")
print('first available at own move: median',st.median(first),'quartiles',st.quantiles(first,n=4))
for ph in range(5):
    t=by_phase[('turns',ph)]
    if t: print(f"  plies {ph*20}-{ph*20+19}: available on {100*by_phase[ph]/t:.1f}% of turns")
