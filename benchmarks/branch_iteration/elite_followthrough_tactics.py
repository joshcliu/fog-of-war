"""After selection, check both second moves on their original and replayed hidden board."""
from collections import Counter
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read,save,sha
from referee import FowBoard,fow_moves,outcome,position_key


def classify(board, reps, action):
    side=board.turn; move=next(m for m in fow_moves(board) if m.uci()==action)
    board.push(move)
    child=position_key(board);reps[child]+=1
    verdict=outcome(board,reps)
    possible=Counter()
    if verdict is None:
        for reply in fow_moves(board):
            board.push(reply);key=position_key(board);reps[key]+=1
            ending=outcome(board,reps)
            possible[ending[0] if ending else "continues"]+=1
            reps[key]-=1;board.pop()
    reps[child]-=1;board.pop()
    win="1-0" if side else "0-1";loss="0-1" if side else "1-0"
    return dict(terminal=verdict,losesImmediately=bool(verdict and verdict[0]==loss),
                forcesWin=bool(verdict and verdict[0]==win or possible and set(possible)=={win}),replyCounts=possible)


def main():
    file=ROOT/"benchmarks/plans/sketch5-elite-followthrough-2026-11-18-v1.json"
    p=read(file);root=ROOT/p["discovery"];selection=read(root/"selection.json")
    manifest=read(root/"review.json")
    assert sha(root/"selection.json")==p["hashes"][str((root/"selection.json").relative_to(ROOT))]
    public={s["game"]:s["path"] for s in read(ROOT/"results/local-elite-precedents-2026-11-16-v1/selection.json")["positions"]}
    rows=[]; counts=Counter()
    for c in p["cases"].values():
        board,reps,clocks,views=position(p,c)
        path=public[c["originGame"]]
        assert sha(ROOT/path)==manifest["publicPins"][path]
        frames=read(ROOT/path)["frames"][:c["ply"]+1]
        side=c["side"]; own=views[side]
        assert own["observations"]==[f[side] for f in frames]
        assert all(frames[int(i)+1]["move"]==m for i,m in own["ownMoves"].items())
        assert abs(own["clock"]-frames[-1]["clocks"][int(side=="black")])<.001
        original=FowBoard();repetitions=Counter({position_key(original):1})
        for f in frames[1:]:
            original.push_uci(f["move"]);repetitions[position_key(original)]+=1
        same=position_key(original)==position_key(board)
        decisions={}
        for name,b,r in (("recorded",original,repetitions),("branch",board,reps)):
            assert outcome(b,r) is None
            vals=[classify(b,r,m) for m in c["actions"]]
            decisions[name]=vals
            for label in ("losesImmediately","forcesWin"):
                counts[f"{name}Different_{label}"]+=vals[0][label]!=vals[1][label]
        counts["distinctHiddenStates"]+=not same
        rows.append(dict(case=c["index"],game=c["originGame"],moves=c["actions"],samePosition=same,outcomes=decisions))
    out=ROOT/"results/local-elite-followthrough-physical-audit-2026-11-18-v1.json"
    save(out,dict(source=sha(file),selection=sha(root/"selection.json"),code=sha(Path(__file__)),counts=counts,rows=rows,
         interpretation="Post-selection physics on the archived states. All defender replies are legal fog moves; a forcing classification requires victory against every reply. Other choices can differ strategically. No new strength outcomes."))
    print(counts)

if __name__=="__main__":
    with compute_slot("audit private equality and two-ply tactical outcomes of expert plans"):main()
