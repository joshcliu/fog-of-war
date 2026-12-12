"""Restore a private learner, intervene once, then let the same learner play the rest."""
import argparse
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
import numpy as np
from benchmarks.continuation_value.actor_v3 import digest
from benchmarks.plan_returns.terminal_player import Seat
from research.full_menu_player import Player
from research.terminal_plan_player import load


class StudentFork:
    def __init__(self, side, encoder, weights, original_seed, continuation_seed):
        self.actor = Seat(side=="white", encoder, np.random.default_rng(original_seed), "plan", weights=weights)
        self.continuation_seed = continuation_seed
        self.stage = "initial"
        self.pending = 0

    def state(self):
        h = self.actor.history
        return dict(ply=h.ply, endpoint=h.ply, observation=self.view,
                    legal=sorted(m.uci() for m in h.tracker.legal_moves()))

    def observe(self, value):
        self.view = value
        self.actor.history.observe(value)

    def handle(self, q):
        op = q["op"]
        if op == "restore":
            assert self.stage == "initial" and set(q)=={"op","seconds","observations","ownMoves"}
            self.stage = "restored"
            views, own = q["observations"], q["ownMoves"]
            assert views and ((len(views)-1)%2==0) == self.actor.history.white
            used = {}
            for ply, view in enumerate(views):
                self.observe(view)
                if ply<len(views)-1 and (ply%2==0)==self.actor.history.white:
                    sampled,_ = self.actor.choose()
                    assert sampled.uci()==own[str(ply)]
                    self.actor.history.tracker.record_move(sampled)
                    used[str(ply)] = sampled.uci()
            assert used==own
            data = dict(observations=views,ownMoves=own)
            return dict(**self.state(),complete=True,worlds=None,
                        updates=dict(option=self.actor.policy.option,turn=self.actor.policy.turn),
                        transcriptSha256=digest(data))
        if op=="force":
            assert self.stage=="restored" and set(q)=={"op","move"}
            original, legal = self.actor.choose()
            move = chess.Move.from_uci(q["move"])
            assert move in legal
            self.actor.history.tracker.record_move(move)
            self.actor.policy.rng = np.random.default_rng(self.continuation_seed)
            self.stage = "playing"
            return dict(forced=move.uci(),original=original.uci(),ply=self.actor.history.ply,
                        turn=self.actor.policy.turn,option=self.actor.policy.option)
        assert self.stage=="playing"
        if op=="observe":
            assert set(q)=={"op","observation"}
            self.observe(q["observation"])
            self.pending += 1
            return dict(queued=self.pending)
        if op=="play":
            assert set(q)=={"op","clock","increment","iterations"} and q["iterations"] is None
            assert self.pending==2 and q["clock"]>0
            start=time.monotonic()
            self.pending=0
            state=self.state()
            move,_=self.actor.choose()
            self.actor.history.tracker.record_move(move)
            return dict(**state,move=move.uci(),seconds=time.monotonic()-start,
                        row=dict(move=move.uci(),source="reward-student",error=None,budgetSeconds=q["clock"],
                                 option=self.actor.policy.option,turn=self.actor.policy.turn))
        raise ValueError(op)


def main():
    args=argparse.ArgumentParser()
    args.add_argument("--encoder",type=Path,required=True)
    args.add_argument("--weights",type=Path,required=True)
    args.add_argument("--original-seed",type=int,required=True)
    args.add_argument("--continuation-seed",type=int,required=True)
    a=args.parse_args()
    first=json.loads(sys.stdin.readline())
    assert set(first)=={"side"} and first["side"] in ("white","black")
    state=StudentFork(first["side"],Player(a.encoder),load(a.weights),a.original_seed,a.continuation_seed)
    print(json.dumps(dict(ready=True,pid=os.getpid())),flush=True)
    for line in sys.stdin:
        q=json.loads(line)
        if q=={"op":"close"}:
            print(json.dumps(dict(closed=True)),flush=True)
            return
        print(json.dumps(state.handle(q),allow_nan=False),flush=True)


if __name__=="__main__":
    main()
