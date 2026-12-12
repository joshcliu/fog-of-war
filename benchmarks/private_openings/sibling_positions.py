"""Find legal alternatives to the last hidden move with an identical actor transcript."""
from collections import Counter
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.private_openings.hidden_approaches import stable
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.compute_slot import compute_slot

PLAN=ROOT/"benchmarks/plans/local-private-sibling-positions-2026-11-14-v1.json"


def continued(board, move, repetitions, side):
    board.push(move)
    k=position_key(board)
    repetitions[k]+=1
    end=outcome(board,repetitions)
    repetitions[k]-=1
    board.pop()
    return 1.0 if end is None else .5 if end[0]=="1/2-1/2" else float((end[0]=="1-0")==side)


def sibling(board, repetitions, actual, side, actor_view, seed):
    plausible={}
    true_child=board.copy(stack=False)
    true_child.push(actual)
    true_key=position_key(true_child)
    true_menu=set(fow_moves(true_child))
    assert observation(true_child,side)==actor_view
    for other in fow_moves(board):
        if other==actual:
            continue
        board.push(other)
        if observation(board,side)==actor_view:
            key=position_key(board)
            repetitions[key]+=1
            if key!=true_key and outcome(board,repetitions) is None and set(fow_moves(board))==true_menu:
                plausible.setdefault(key,other)
            repetitions[key]-=1
        board.pop()
    if not plausible:
        return None
    other=random.Random(seed).choice(sorted(plausible.values(),key=lambda m:m.uci()))
    alternative=board.copy(stack=False)
    alternative.push(other)
    return true_child,alternative,other,len(plausible),sorted(true_menu,key=lambda m:m.uci())


def main():
    plan=read(PLAN)
    folder=ROOT/plan["archive"]
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    rows=[]
    games=[]
    for path in sorted(folder.glob("population*/game/replay.json")):
        g=read(path)
        spec=read(path.with_name("summary.json"))
        side=spec["color"]=="white"
        assert g[spec["color"]]=="Private opening"
        board=FowBoard()
        reps=Counter({position_key(board):1})
        frames=g["frames"]
        count=0
        for i,f in enumerate(frames[1:],1):
            actual=chess.Move.from_uci(f["move"])
            if i>=8 and board.turn!=side and i+1<len(frames):
                count+=1
                pair=sibling(board,reps,actual,side,f[spec["color"]],stable(plan["seed"],g["id"],i))
                if pair:
                    left,right,other,n,menu=pair
                    # Score the played move only after fixing the alternative board.
                    chosen=chess.Move.from_uci(frames[i+1]["move"])
                    assert chosen in menu
                    scores=[]
                    for b in (left,right):
                        k=position_key(b)
                        reps[k]+=1
                        scores.append([continued(b,m,reps,side) for m in menu])
                        reps[k]-=1
                    keep=[m.uci() for j,m in enumerate(menu) if min(s[j] for s in scores)==1.]
                    j=menu.index(chosen)
                    values=[s[j] for s in scores]
                    rows.append(dict(game=g["id"],ply=i,viewHash=stable(f[spec["color"]]),realReply=actual.uci(),
                                otherReply=other.uci(),alternatives=n,own=chosen.uci(),ownScores=values,
                                survivalFlip=sorted(values)==[0.,1.], commonSurviving=keep,
                                bothHaveEscape=all(max(s)==1. for s in scores)))
            board.push(actual)
            reps[position_key(board)]+=1
        games.append(dict(game=g["id"],decisions=count,replaySha=sha(path)))
    assert len(games)==48
    groups={r["game"] for r in rows}
    flips=[r for r in rows if r["survivalFlip"]]
    rescuable=[r for r in flips if r["commonSurviving"]]
    active={r["game"] for r in rescuable}
    result=dict(games=len(games),decisions=sum(g["decisions"] for g in games),pairs=len(rows),
                gamesWithPairs=len(groups),survivalFlips=len(flips),flipsWithCommonEscape=len(rescuable),
                gamesWithEscapableFlips=len(active), individuallyEscapableButNoCommonEscape=sum(
                    r["bothHaveEscape"] and not r["commonSurviving"] for r in rows),
                passed=len(rows)>=100 and len(groups)>=20 and len(rescuable)>=12 and len(active)>=8,
                protocolSha=sha(PLAN),sourceSha=sha(Path(__file__)))
    save(out/"games.json",games)
    save(out/"pairs.json",rows)
    save(out/"result.json",result)
    print(result)


if __name__=="__main__":
    with compute_slot("authentic counterfactual private-history sibling feasibility"):
        main()
