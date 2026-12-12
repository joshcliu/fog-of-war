"""Independently grade the private policies against the arena referee on recorded boards."""
from collections import Counter
from pathlib import Path
import sys

from benchmarks.v7_target_structure import hidden_choice_study as study

ref, chess=study.tactic.ref,study.tactic.chess
VALUES={chess.PAWN:1,chess.KNIGHT:3,chess.BISHOP:3,chess.ROOK:5,chess.QUEEN:9,chess.KING:0}


def balance(b,us):
    return sum(value*(len(b.pieces(kind,us))-len(b.pieces(kind,not us))) for kind,value in VALUES.items())


def step(b,m,old):
    child=b.copy(stack=False)
    child.push(m)
    new=old.copy()
    new[ref.position_key(child)]+=1
    return child,new


def evaluate(b,counts,setup,cashouts):
    us=b.turn
    win="1-0" if us else "0-1"
    original=balance(b,us)
    after,seen=step(b,chess.Move.from_uci(setup),counts)
    assert ref.outcome(after,seen) is None
    first=ref.observation(after,us)
    report={}
    for reply in ref.fow_moves(after):
        next_board,rep=step(after,reply,seen)
        end=ref.outcome(next_board,rep)
        key=first,ref.observation(next_board,us)
        entry=dict(end=end,follow=None,success=bool(end and end[0]==win))
        if end is None and key in cashouts:
            m=chess.Move.from_uci(cashouts[key])
            assert m in ref.fow_moves(next_board)
            piece=next_board.piece_type_at(m.to_square)
            after_our,rep2=step(next_board,m,rep)
            if piece in (chess.KNIGHT,chess.BISHOP,chess.ROOK,chess.QUEEN) and ref.outcome(after_our,rep2) is None:
                floors=[]
                for counter in ref.fow_moves(after_our):
                    last,_=step(after_our,counter,rep2)
                    floors.append(balance(last,us)-original)
                entry.update(follow=m.uci(),floor=min(floors),success=min(floors)>=3)
        report[reply.uci()]=entry
    return ref.observation(after,not us),report


def main():
    plan=study.read(study.PLAN)
    summary=study.read(study.OUT/"result.json")
    assert summary["protocol"]==study.digest(study.PLAN)
    audits=[]
    for split,results in summary["splits"].items():
        for hit in results["hits"]:
            index=hit["index"]
            rec=study.read(study.OUT/f"{split}-{index:02}.json")
            seal=study.read(study.OUT/(split+"-sealed.json"))[index]
            assert study.digest(study.OUT/seal["file"])==seal["sha256"]
            c=plan["cases"][split][index]
            g=study.panel.game(study.ROOT/c["path"])
            board=ref.FowBoard()
            counts=Counter([ref.position_key(board)])
            for frame in g["frames"][1:c["ply"]+1]:
                board,counts=step(board,chess.Move.from_uci(frame["move"]),counts)
            side=study.panel.SIDES[c["side"]]
            turns=study.history.private_turns(g["frames"],side,c["ply"]//2+1)
            _,roots,sha=study.history.support(side,[(m,views) for _,m,views,_ in turns])
            assert sha==rec["support"] and board.fen(en_passant="fen",promoted=True) in {r.fen(en_passant="fen",promoted=True) for r in roots}
            assert board.halfmove_clock==0
            base_sight,ordinary=evaluate(board,counts,c["ordinary"],{})
            actual=g["frames"][c["ply"]+2]["move"]
            arms={}
            for m in rec["selected"]:
                policy={tuple(r["sights"]):r["action"] for r in rec["followups"][m]}
                view,rows=evaluate(board,counts,m,policy)
                same_input=view==base_sight and rows.keys()==ordinary.keys()
                arms[m]=dict(view=view,rows=rows,successful=sum(r["success"] for r in rows.values()),
                             avoiding=[k for k,r in rows.items() if not r["success"]],sameAsRecordedInput=same_input,
                             projectedRecordedReply=rows[actual] if same_input else None)
            a,b=arms.values()
            blind=(min(a["rows"][k]["success"]+b["rows"][k]["success"] for k in a["rows"]) if
                   a["view"]==b["view"] and a["rows"].keys()==b["rows"].keys() else int(not a["avoiding"])+int(not b["avoiding"]))
            revealed=int(not a["avoiding"])+int(not b["avoiding"])
            assert blind>=1
            audits.append(dict(source=c["path"],index=index,split=split,ply=c["ply"],side=side,
                               original=c["ordinary"],recordedReply=actual,originalResult=g["result"],worlds=rec["worlds"],
                               board=board.fen(),hiddenCoinFloor=blind/2,revealedCoinFloor=revealed/2,arms=arms))
    study.write(study.OUT/"independent-board-audit.json",dict(protocol=study.digest(study.PLAN),
                checker=study.digest(Path(__file__)),checked=len(audits),positions=audits))


if __name__=="__main__":
    main()
