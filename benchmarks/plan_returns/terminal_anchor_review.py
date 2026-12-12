"""Recompute native benchmark scores and inspect private decisions in each king loss."""
from collections import Counter,defaultdict
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard,observation,fow_moves
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.filter_fit import targets
from benchmarks.plan_returns.terminal_player import Seat
from benchmarks.submission_composition.study import read, save
from research.full_menu_player import Player
from research.terminal_plan_player import distribution,load


def review():
    out=ROOT/"results/sketch5-terminal-plan-anchors-2026-11-16-v1"
    dest=ROOT/"results/local-terminal-anchor-review-2026-11-16-v1"
    dest.mkdir(exist_ok=False)
    p=read(out/"protocol.json")
    claimed=read(out/"result.json")
    enc=Player(ROOT/p["encoder"]);weights={k:load(ROOT/v) for k,v in p["models"].items()}
    assert claimed["completed"]==len(p["games"])==144
    totals=defaultdict(Counter);details=[]
    for g in p["games"]:
        folder=out/g["id"]/"game"
        audit=read(folder/"audit.json")
        game=read(folder/"replay.json");score=read(folder/"score.json")
        white=g["white"];side="white" if white else "black"
        stream=game["frames"]; board=FowBoard()
        assert not score["failedSide"] and len(stream)==audit["plies"]+1 and score["spec"]==g
        counts=totals[(g["model"],g["opponent"])]
        counts.update(games=1,points=score["points"],plies=audit["plies"],forfeits=0)
        actor=Seat(white,enc,np.random.default_rng(g["seed"]),"plan",weights=weights[g["model"]])
        for ply,(frame,after) in enumerate(zip(stream,stream[1:])):
            assert frame[side]==observation(board,white)
            actor.history.observe(frame[side])
            if white==board.turn:
                move,legal=actor.choose();assert move.uci()==after["move"]
                if ply==len(stream)-2 and score["points"]==0 and game["reason"]=="King capturable":
                    # The actor's probabilities and legal moves are fixed before inspecting the physical board.
                    m=actor.history.menu(legal,enc);w=actor.policy.w;option=actor.policy.option
                    features=np.maximum(0,m.features@w["hidden.weight"].T+w["hidden.bias"])
                    logits=m.prior+features@w["scores.weight"][option]+w["scores.bias"][option]
                    allowed=np.flatnonzero(~m.certain)
                    if len(allowed)==0:allowed=np.arange(len(legal))
                    prob=np.zeros(len(legal));prob[allowed]=distribution(logits[allowed])
                    idx=legal.index(move);rank=1+int((prob>prob[idx]).sum())
                    truth=targets(board,legal).astype(bool)
                    assert truth[idx] and set(legal)==set(fow_moves(board))
                    board.push(move); attackers=list(board.attackers(not white,board.king(white)));board.pop()
                    assert attackers
                    hidden=all(frame[side][sq]=="?" for sq in attackers)
                    counts.update(terminalKingLoss=1,allAttackersHidden=int(hidden),actualEscape=int((~truth).any()),
                        modeActuallySafe=int(not truth[prob.argmax()]),sampledMode=int(rank==1),
                        materialAhead=int(material(board,white)>0))
                    details.append(dict(id=g["id"],ply=ply,side=side,view=frame[side],played=move.uci(),rank=rank,
                        modal=legal[prob.argmax()].uci(),modalDanger=bool(truth[prob.argmax()]),unsafeMass=float(prob@truth),
                        actualSafeMoves=int((~truth).sum()),legal=len(legal),attackers=[chess.square_name(s) for s in attackers],
                        allAttackersHidden=hidden,material=material(board,white)))
                actor.history.tracker.record_move(move)
            board.push_uci(after["move"])
    for (model,opp),cnt in totals.items():
        assert cnt["games"]==24 and cnt["points"]==claimed["scores"][opp]["points"][model]
    save(dest/"positions.json",details)
    summary={model:{opp:dict(totals[model,opp]) for opp in claimed["scores"]} for model in weights}
    save(dest/"review.json",summary)
    print(summary)


def material(board,white):
    values=(0,1,3,3,5,9,0)
    return sum(values[p.piece_type]*(1 if p.color==white else -1) for p in board.piece_map().values())


if __name__=="__main__":
    with compute_slot("review every external-protocol native benchmark ending"):review()
