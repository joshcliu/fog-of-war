"""Evaluate a legal proposal by playing successor private observations on a sampled board."""
from collections import Counter
import copy

import numpy as np
import chess
from referee import FowBoard,fow_moves,observation,outcome,position_key
from research.private_action_returns import History
from research.terminal_plan_player import TerminalPlanPlayer,distribution


def proposal_probabilities(history, moves, encoder, weights):
    menu=history.menu(moves,encoder)
    state=encoder.states(history.view,history.memory[:64],True,history.ply)[0]
    mix=distribution(weights["mix.weight"]@state+weights["mix.bias"])
    hidden=np.maximum(0.,menu.features@weights["hidden.weight"].T+weights["hidden.bias"])
    logits=menu.prior[:,None]+hidden@weights["scores.weight"].T+weights["scores.bias"]
    allowed=np.flatnonzero(~menu.certain)
    if not len(allowed):allowed=np.arange(len(moves))
    probabilities=np.zeros(len(moves))
    probabilities[allowed]=sum(mix[o]*distribution(logits[allowed,o]) for o in range(len(mix)))
    assert abs(probabilities.sum()-1)<1e-8
    return {m.uci():float(p) for m,p in zip(moves,probabilities,strict=True)}


def continuation(fen, own, proposal, opponent, encoder, model, actor_weights, original_weights, seeds, horizon):
    board=FowBoard(fen)
    us=board.turn
    assert own.white==us and observation(board,us)==own.tracker.current
    other=History(not us)
    other.tracker.rights=int(board.clean_castling_rights()) & int(board.occupied_co[not us])
    other.ply=own.ply-1
    other.observe(observation(board,not us))
    histories={us:copy.deepcopy(own),not us:other}
    policies={us:TerminalPlanPlayer(actor_weights,np.random.default_rng(seeds[0])),
              not us:TerminalPlanPlayer(original_weights,np.random.default_rng(seeds[1]))}
    repeats=Counter({position_key(board):1})
    assert outcome(board,repeats) is None
    for i in range(horizon):
        side=board.turn;h=histories[side]
        moves=sorted(h.tracker.legal_moves(),key=lambda m:m.uci())
        assert set(moves)==set(fow_moves(board))
        if i==0:
            move=chess.Move.from_uci(proposal)
            assert move in moves
        else:
            menu=h.menu(moves,encoder)
            if side!=us and opponent=="factored":
                index=model.choices(menu)["factored"]
            else:
                state=encoder.states(h.view,h.memory[:64],True,h.ply)[0]
                index=policies[side].choose(state,menu)
            move=moves[index]
        h.tracker.record_move(move)
        board.push(move)
        repeats[position_key(board)]+=1
        terminal=outcome(board,repeats)
        if terminal:
            score=.5 if terminal[0]=="1/2-1/2" else float((terminal[0]=="1-0")==us)
            return score,i+1,terminal[1]
        for seat,history in histories.items():history.observe(observation(board,seat))
    return .5,horizon,"horizon"
