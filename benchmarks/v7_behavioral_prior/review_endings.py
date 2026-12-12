"""Review the king losses in two completed, oppositely scoring v7 opening-prior pairs."""
from collections import Counter
import gzip
import json
from pathlib import Path

import chess
from benchmarks.greek_gift_model.first_king_loss import FowBoard, fow_moves, grade_move, observation, outcome, position_key
from benchmarks.greek_gift_model.prepare_defense import compute_slot, save
from benchmarks.v7_behavioral_prior.field_review import OUT


def ending(folder):
    replay = json.load(gzip.open(folder/"replay.json.gz","rt"))
    board=FowBoard()
    repetitions=Counter({position_key(board):1})
    frames=replay["frames"]
    for f in frames[1:-1]:
        board.push(board.parse_uci(f["move"]))
        repetitions[position_key(board)]+=1
    side="white" if board.turn else "black"
    ply=len(frames)-2
    own_view=frames[-2][side]
    assert own_view==observation(board,board.turn) and replay["reason"]=="King capturable"
    chosen=board.parse_uci(frames[-1]["move"])
    options={m.uci():grade_move(board,m,own_view,repetitions) for m in fow_moves(board)}
    assert options[chosen.uci()]["end"]=="loss"
    with gzip.open(folder/(side+".jsonl.gz"),"rt") as stream:
        log=[json.loads(line) for line in stream]
    trace=log[ply//2] if len(log)>ply//2 else None
    assert trace is None or trace["move"]==chosen.uci()
    king=board.king(board.turn)
    board.push(chosen)
    sqs=list(board.attackers(board.turn,board.king(not board.turn)))
    return dict(game=folder.name,side=side,ply=ply+1,move=chosen.uci(),king=chess.square_name(king),
                attack=[dict(square=chess.square_name(s),piece=board.piece_at(s).symbol(),privateBefore=own_view[s]) for s in sqs],
                ending=options[chosen.uci()],safeOnActualBoard=[a for a,r in options.items() if r["end"]!="loss"],
                bank=frames[-2]["clocks"][int(side=="black")],
                trace={k:trace[k] for k in ("decisionSource","positions","rootWorlds","iterations","beliefSeconds") if k in trace} if trace else None)


def main():
    rows=[ending(OUT/"match"/(pair+"-"+arm)) for pair in ("v7-2684020019-black","auxiliary-2684022006-black")
          for arm in ("off","weighted")]
    save(OUT/"two-matched-endings.json",{"selection":"Two opposite net outcomes among three pairs diverging after first intervention at 95 audited games. Illustrative postgame analysis. A safe move on the referee board need not work on other compatible boards.", "rows":rows})
    for r in rows:
        print(r["game"],r["side"],r["ply"],r["move"], r["attack"],len(r["safeOnActualBoard"]),r["trace"])


if __name__=="__main__":
    with compute_slot("Reconstruct four match endings from moves and private visibility"):
        main()
