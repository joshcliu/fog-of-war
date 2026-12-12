"""Play the terminal-reward checkpoint using the MIT observation-only bot protocol."""
from pathlib import Path
import argparse
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
from research.private_action_returns import History
from research.full_menu_player import Player
from research.terminal_plan_player import TerminalPlanPlayer, load


class Seat:
    def __init__(self, white, encoder, rng, mode, *, weights=None, returns=None, learning=False):
        self.history = History(white)
        self.encoder = encoder
        self.mode = mode
        self.returns = returns
        self.policy = TerminalPlanPlayer(weights,rng,learn=learning) if mode=="plan" else None

    def choose(self):
        h = self.history
        moves = sorted(h.tracker.legal_moves(),key=lambda m:m.uci())
        menu = h.menu(moves,self.encoder)
        if self.mode=="plan":
            state = self.encoder.states(h.view,h.memory[:64],True,h.ply)[0]
            idx = self.policy.choose(state,menu)
        elif self.mode=="factored":
            idx = self.returns.choices(menu)["factored"]
        elif self.mode=="prior":
            idx = int(np.argmax(menu.prior))
        else:
            raise ValueError(self.mode)
        return moves[idx], moves


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--encoder",required=True,type=Path)
    ap.add_argument("--checkpoint",required=True,type=Path)
    ap.add_argument("--seed",required=True,type=int)
    a = ap.parse_args()
    if sys.stdin.readline().strip()!="fow":
        raise ValueError("Expected MIT handshake")
    side,base,inc = sys.stdin.readline().split()
    assert side in ("w","b") and float(base)>0 and float(inc)>=0
    seat = Seat(side=="w",Player(a.encoder),np.random.default_rng(a.seed),"plan",weights=load(a.checkpoint))
    print("ready",flush=True)
    for raw in sys.stdin:
        line = raw.strip()
        if line in ("","quit"):
            return
        if len(line)==64 and set(line)<=set("?-PNBRQKpnbrqk"):
            seat.history.observe(line)
        else:
            assert float(line)>0
            move,_ = seat.choose()
            seat.history.tracker.record_move(move)
            print("move "+move.uci(),flush=True)


if __name__=="__main__":
    main()
