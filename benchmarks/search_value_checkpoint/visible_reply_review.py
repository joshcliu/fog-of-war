"""Score a strictly private model of opponent errors on frozen whole-game decisions."""
from collections import Counter
from pathlib import Path
import json
import sys
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.leaf_learning.closed_review import danger
from benchmarks.submission_composition.study import read,save,sha
from research.private_action_returns import History
from research.visible_reply_prior import reply_weights
from referee import FowBoard,fow_moves,observation
import chess


def main():
    design=read(Path(__file__).with_name("visible-reply-design.json"))
    for k,v in design["pins"].items(): assert sha(ROOT/k)==v,k
    root=ROOT/design["study"]
    finished=read(root/"independent-review.json")
    plan=read(root/"protocol.json")
    assert finished["games"]==176
    groups={}
    for spec in plan["games"]:
        if spec["stage"]!="population" or spec["arm"]!="combined": continue
        folder=root/"combined"/spec["id"]/"game"
        side=spec["color"]=="white"
        h=History(side)
        board=FowBoard()
        replay=read(folder/"replay.json")
        totals=Counter()
        for frame,nxt in zip(replay["frames"],replay["frames"][1:]):
            own_turn=side==board.turn
            h.observe(frame[spec["color"]])
            move=chess.Move.from_uci(nxt["move"])
            if own_turn:
                menu=sorted(h.tracker.legal_moves(),key=lambda m:m.uci())
                assert move in menu
                if frame["ply"]>=16:
                    w=reply_weights(h,menu)
                    assert set(fow_moves(board))==set(menu) and observation(board,side)==frame[spec["color"]]
                    exposed=np.asarray([danger(board,m,side) for m in menu])
                    removed=w==0
                    totals["removedActuallySafe"]+=int((removed&~exposed).sum())
                    if not exposed.all():
                        totals["turns"]+=1;totals["activated"]+=int(removed.any())
                        totals["excludedPlayed"]+=int(removed[menu.index(move)])
                        totals["exposedPlayed"]+=int(exposed[menu.index(move)])
                        totals["uniform"]+=float(exposed.mean())
                        totals["private"]+=float(w@exposed)
                h.tracker.record_move(move)
            board.push(move)
        groups.setdefault((spec["opponent"],spec["seed"]),Counter()).update(totals)
    assert len(groups)==36
    totals=sum(groups.values(),Counter())
    rng=np.random.default_rng(378616)
    rows=np.array([[g["uniform"],g["private"],g["turns"]] for g in groups.values()])
    draw=rows[rng.integers(0,len(rows),size=(20000,len(rows)))].sum(axis=1)
    ci=np.quantile((draw[:,0]-draw[:,1])/draw[:,2],[.025,.975]).tolist()
    gain=1-totals["private"]/totals["uniform"]
    passed=(totals["removedActuallySafe"]==0 and totals["excludedPlayed"]/totals["turns"]<=.005
            and gain>=.25 and ci[0]>0)
    result=dict(games=72,groups=len(groups),counts=dict(totals),relativeReduction=gain,pairedRateReduction95=ci,
                gate=bool(passed),playingResults=sha(root/"independent-review.json"),design=sha(Path(__file__).with_name("visible-reply-design.json")))
    out=ROOT/"results/local-search-value-checkpoint-2026-11-16-rc1/visible-replies.json"
    if out.exists():assert read(out)==result
    else:save(out,result)
    print(json.dumps(result))

if __name__=="__main__":
    with compute_slot("sealed private defender model check"):main()
