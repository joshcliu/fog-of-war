"""Describe frozen validation disagreements for the validation-selected training seed."""
from collections import Counter
import math
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard
from benchmarks.private_teacher.fit_study import read, write
from benchmarks.compute_slot import compute_slot


def analyze(study, review):
    seed=read(study/'selection.json')['validationWinner']
    control,treatment=[read(review/f'{mode}-{seed}-predictions.json') for mode in ('control','reveal')]
    plan=read(study/'protocol.json')
    collection=ROOT/plan['collection']
    candidates=[]
    counts=Counter()
    refs={}
    for a,b in zip(control,treatment,strict=True):
        assert (a['family'],a['ply'],a['side'],a['legal']) == (b['family'],b['ply'],b['side'],b['legal'])
        # Rank both alternatives privately before examining the actual position.
        amove,bmove=[r['legal'][max(range(len(r['legal'])),key=r['logProbabilities'].__getitem__)] for r in (a,b)]
        if amove==bmove:
            counts['agree']+=1
            continue
        counts['disagree']+=1
        index,ply,side=a['index'],a['ply'],a['side']
        if index not in refs:
            refs[index]=read(collection/f'game-{index:04d}/referee.json')
        frame=refs[index]['frames'][ply]
        board=FowBoard(frame['fen'])
        def attackers(uci):
            child=board.copy(stack=False)
            child.push(chess.Move.from_uci(uci))
            return [chess.square_name(s) for s in child.attackers(child.turn,child.king(not child.turn))]
        aa,ba=attackers(amove),attackers(bmove)
        counts[f'{bool(aa)}->{bool(ba)}']+=1
        if bool(aa)==bool(ba):
            continue
        dangerous=bmove if ba else amove
        j=a['legal'].index(dangerous)
        shift=math.exp(b['logProbabilities'][j])-math.exp(a['logProbabilities'][j])
        # Store the pre-move private view. The attacker on the resulting board
        # can be on a square revealed by the chosen action.
        seen={s:frame[side][chess.parse_square(s)] for s in aa+ba}
        candidates.append(dict(game=index,ply=ply,side=side,privateView=frame[side],teacher=a['legal'][a['target']],
                               control=amove,reveal=bmove,controlAttackers=aa,revealAttackers=ba,
                               attackerSquareInPreMoveView=seen,probabilityShiftOnDangerousAction=shift))
    examples={}
    for key,want in [('avoided',False),('introduced',True)]:
        options=[r for r in candidates if bool(r['revealAttackers'])==want]
        if options:
            examples[key]=max(options,key=lambda r:abs(r['probabilityShiftOnDangerousAction']))
    return dict(seed=seed,counts=counts,examples=examples,
                selection='Validation seed winner. One example each of avoided and introduced immediate loss under greedy actions, chosen by largest absolute treatment-control probability shift on the dangerous move. Teacher trajectories only.')

if __name__=='__main__':
    with compute_slot('reveal-private-position-comparison'):
        write(Path(sys.argv[3]),analyze(Path(sys.argv[1]),Path(sys.argv[2])))
