"""Supply a bounded, opponent-conditioned chance prior to a completed Resolve search root."""
from collections import deque
from contextvars import ContextVar
import json
import math
from pathlib import Path
import time

from referee import FowBoard, fow_moves, observation, position_key
from reply_features import ReplyRates
from reply_posterior import capturable, forecast, full_roots

ACTIVE = ContextVar("active_reply_model_controller", default=None)


def infer_mass(previous, fens, views, table, ply, deadline):
    if (previous is None or not full_roots(previous) or len(previous["roots"]) > 16
            or previous["ply"]+2 != ply or not 2 <= len(fens) <= 32 or len(views)!=3 or ply>48):
        return None
    boards = [FowBoard(fen) for fen in fens]
    keys = [position_key(b) for b in boards]
    if len(set(keys)) != len(keys):
        return None
    side = boards[0].turn
    if any(b.turn!=side or observation(b,side)!=views[2] for b in boards):
        return None
    mass = dict.fromkeys(keys,0.)
    for fen in previous["roots"]:
        if time.monotonic() >= deadline:
            return None
        board=FowBoard(fen)
        if board.turn!=side or observation(board,side)!=views[0]:
            return None
        legal={m.uci():m for m in fow_moves(board)}
        if previous["move"] not in legal:
            continue
        board.push(legal[previous["move"]])
        if capturable(board) or observation(board,side)!=views[1]:
            continue
        context=f"{int(not side)}:{ply-1}:{observation(board,not side)}"
        replies={m.uci():m for m in fow_moves(board)}
        dist=forecast(table.get(context),list(replies))
        for name,move in replies.items():
            if time.monotonic() >= deadline:
                return None
            board.push(move)
            key=position_key(board)
            if key in mass:
                mass[key]+=dist[name]
            board.pop()
    if time.monotonic()>=deadline or min(mass.values())<=0:
        return None
    total=math.fsum(mass.values())
    return [.25/len(keys)+.75*mass[k]/total for k in keys]


def alpha_for(boards, old):
    actor=ACTIVE.get()
    if actor is None or actor.last_row is None or actor.prior_event is not None:
        return old
    snap=actor.enum.snapshot
    if (snap is None or snap.coverage!="exact" or snap.size!=len(boards) or not 2<=snap.size<=32
            or snap.endpoint!=actor.history.ply or snap.digest!=actor.enum.digest):
        return old
    actor.enum.validate(snap)
    import fow_bounded
    turn=fow_bounded.CURRENT
    now=time.monotonic()
    if turn is None or turn.search_deadline-now<.25:
        return old
    fens=[b.fen(en_passant="fen") for b in boards]
    mass=infer_mass(actor.last_row, fens, list(actor.own_views), actor.reply_rates, snap.endpoint,
                    min(now+.045,turn.search_deadline-.15))
    if mass is None:
        return old
    prior=[1.]*len(mass) if old is None else old
    if len(prior)!=len(mass) or any(w<0 or not math.isfinite(w) for w in prior):
        raise ValueError("Invalid Resolve prior")
    mixed=[p*w for p,w in zip(mass,prior,strict=True)]
    total=math.fsum(mixed)
    if total<=0:
        return old
    alpha=[w/total for w in mixed]
    actor.prior_event=dict(endpoint=snap.endpoint,digest=snap.digest,roots=fens,mass=mass,alpha=alpha,
                           seconds=time.monotonic()-now)
    return alpha


def install():
    from benchmarks.misty_catastrophe_shortcircuit import policy
    base=policy.Controller
    path=Path(__file__).with_name("reply-model.json")
    rates=ReplyRates(json.loads(path.read_text()))
    class ReplyController(base):
        def __init__(self,*args,**kwargs):
            self.last_row=None
            self.own_views=deque(maxlen=3)
            self.reply_rates=rates
            self.prior_event=None
            super().__init__(*args,**kwargs)

        def accept(self,observations):
            observations=tuple(observations)
            super().accept(observations)
            self.own_views.extend(observations)

        def play(self,*args,**kwargs):
            self.prior_event=None
            token=ACTIVE.set(self)
            try:
                move,row=super().play(*args,**kwargs)
            finally:
                ACTIVE.reset(token)
            if self.prior_event is not None:
                row["replyChancePrior"]=self.prior_event
            self.last_row=({k:row[k] for k in ("source","snapshot","digest","ply","move","roots")}
                           if row.get("source")=="search" and full_roots(row) else None)
            return move,row
    policy.Controller=ReplyController
