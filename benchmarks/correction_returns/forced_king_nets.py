"""Upper bound on missed forced checking wins, audited under MIT referee rules."""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.belief_value.data import read, save, sha
from benchmarks.compute_slot import compute_slot

PLAN = ROOT / "benchmarks/plans/local-forced-king-net-opportunities-2026-11-14.json"


def wins(board, reps, move):
    side = board.turn
    board.push(move)
    try:
        if not board.is_attacked_by(side, board.king(not side)):
            return False
        # The referee ends an exposed own king before the defender has to reply.
        if board.is_attacked_by(not side, board.king(side)):
            return False
        if board.halfmove_clock >= 100 or (reps is not None and reps[position_key(board)]+1 >= 3):
            return False
        replies = fow_moves(board)
        if not replies:
            return False
        for reply in replies:
            board.push(reply)
            fatal = board.is_attacked_by(side, board.king(not side))
            board.pop()
            if not fatal:
                return False
        return True
    finally:
        board.pop()


def literal_verify(board, reps, move):
    side = board.turn
    copy = board.copy(stack=False)
    copy.push(move)
    history = reps.copy()
    history[position_key(copy)] += 1
    assert outcome(copy,history) is None and copy.is_attacked_by(side,copy.king(not side))
    replies = fow_moves(copy)
    assert replies
    for reply in replies:
        copy.push(reply)
        key=position_key(copy)
        history[key]+=1
        o = outcome(copy,history)
        assert o==("1-0" if side else "0-1","King capturable")
        history[key]-=1
        copy.pop()
    return len(replies)


def scan(path, pins):
    game=read(path/"replay.json")
    spec=read(path/"spec.json")
    side=spec["color"]=="white"
    rows={row["ply"]:row for row in map(json.loads,(path/"candidate.jsonl").read_text().splitlines())}
    board=FowBoard()
    reps=Counter({position_key(board):1})
    turns=0
    hits=[]
    frames=game["frames"]
    for ply,frame in enumerate(frames):
        assert ply==frame["ply"]
        if ply+1==len(frames):
            assert outcome(board,reps)==(game["result"],game["reason"])
            break
        assert outcome(board,reps) is None
        played=frames[ply+1]["move"]
        if board.turn==side:
            turns+=1
            legal=fow_moves(board)
            private=frame[spec["color"]]
            assert observation(board,side)==private
            row=rows[ply]
            assert row["move"]==played
            forced=[m for m in legal if wins(board,reps,m)]
            if forced:
                n_replies={m.uci():literal_verify(board,reps,m) for m in forced}
                sample={tuple(f.split()[:4]):FowBoard(f) for f in row["roots"]}
                supported=Counter()
                for b in sample.values():
                    assert b.turn==side and observation(b,side)==private and set(fow_moves(b))==set(legal)
                    for m in forced:
                        if wins(b,None,m): supported[m.uci()]+=1
                hits.append(dict(ply=ply,played=played,forced=n_replies,capturedOpportunity=played in n_replies,
                                 private=private,roots=len(sample),support=dict(supported),
                                 hypotheticalRepeatHistory="unavailable",source=row["source"]))
        board.push_uci(played)
        reps[position_key(board)]+=1
    assert len(rows)==turns
    for name in ("replay.json","spec.json","candidate.jsonl"):
        f=path/name
        assert sha(f)==pins[str(f.relative_to(ROOT))]
    return dict(id=game["id"],path=str(path.relative_to(ROOT)),side=spec["color"],opponent=spec["opponent"],
                result=game["result"],win=game["result"]==("1-0" if side else "0-1"),turns=turns,hits=hits)


def main():
    with compute_slot("forced king net opportunity census"):
        plan=read(PLAN)
        cohort_path=ROOT/plan["cohort"]
        cohort=read(cohort_path)
        out=ROOT/plan["output"]
        out.mkdir(exist_ok=False)
        pins = dict(cohort["hashes"])
        for folder in cohort["gameFolders"]:
            spec = Path(folder) / "spec.json"
            pins.setdefault(str(spec), sha(ROOT / spec))
        save(out/"input-hashes.json", pins)
        rows=[scan(ROOT/p,pins) for p in cohort["gameFolders"]]
        assert len({r["id"] for r in rows})==72
        missed=[r for r in rows if any(not h["capturedOpportunity"] for h in r["hits"])]
        supported=[r for r in missed if not r["win"] and any(not h["capturedOpportunity"] and h["roots"]>=8
                   and h["roots"] in h["support"].values() for h in r["hits"])]
        nonwins=sum(not r["win"] for r in missed)
        summary=dict(games=len(rows),turns=sum(r["turns"] for r in rows),positions=sum(len(r["hits"]) for r in rows),
                     missedTurns=sum(not h["capturedOpportunity"] for r in missed for h in r["hits"]),
                     missedGames=len(missed),missedEventualNonwins=nonwins,onEightRootsInNonwin=len(supported),
                     pointCeiling=sum(1. if r["result"]!="1/2-1/2" else .5 for r in missed if not r["win"]),
                     passed=len(missed)>=4 and nonwins>=2 and len(supported)>=2)
        save(out/"evidence.json",rows)
        save(out/"summary.json",dict(**summary,pins={str(p.relative_to(ROOT)):sha(p) for p in
             (PLAN,cohort_path,Path(__file__),out/"evidence.json",ROOT/"vendor/mit-starter/referee.py")}))
        print(summary)


if __name__=="__main__": main()
