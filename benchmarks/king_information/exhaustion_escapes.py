"""On previously audited losses, compare a private emergency choice with all one-ply escapes."""
import json
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_certified_emergency.policy import choose
from benchmarks.public_policy.private_stream import Stream
from benchmarks.submission_composition.study import read, save, sha
from referee import FowBoard, fow_moves


def main():
    census = ROOT/"results/frozen-submission-exhaustion-census-2026-11-14.json"
    source = ROOT/"results/sketch5-submission-composition-2026-11-13-v1"
    records = []
    totals = {"empty":Counter(), "nonempty":Counter()}
    for g in read(census)["games"]:
        if not g["lost"]:
            continue
        side = g["side"]
        white = side == "white"
        folder = source/g["game"]/"game"
        assert sha(folder/"replay.json") == g["pins"]["replay.json"]
        frames = read(folder/"replay.json")["frames"]
        t = g["last"]["ply"]
        actor = Stream(side)
        for j,f in enumerate(frames[:t+1]):
            feature = actor.observe(f[side],f["clocks"][int(not white)])
            if feature is not None and j < t:
                actor.record(frames[j+1]["move"])
        name = g["last"]["move"]
        action, info = choose(feature["view"], white, feature["legal"], name, g["last"]["source"],
                              enabled=True,end=float("inf"))
        # Open hidden pieces only after the private intervention has been sealed.
        board = FowBoard()
        for f in frames[1:t+1]:
            board.push_uci(f["move"])
        assert board.turn == white and {m.uci() for m in fow_moves(board)} == set(feature["legal"])
        escapes = []
        for move in fow_moves(board):
            board.push(move)
            if not board.is_attacked_by(not white,board.king(white)):
                escapes.append(move.uci())
            board.pop()
        assert name not in escapes and t+1==frames[-1]["ply"]
        label = "empty" if not g["last"]["worlds"] else "nonempty"
        totals[label].update(losses=1, immediateEscapeExists=bool(escapes),privateFilterEscapes=action in escapes)
        records.append(dict(game=g["game"],side=side,ply=t,source=g["last"]["source"],observed=feature["view"],
                            move=name,privateChoice=action,reason=info["reason"],safeOnActualBoard=sorted(escapes)))
    save(ROOT/"results/frozen-submission-exhaustion-escapes-2026-11-14.json",
         dict(source=sha(census),scope="Candidate's final move; survival of one opponent king capture only.",totals=totals,losses=records))
    print(totals)

if __name__ == "__main__":
    with compute_slot("verify possible one-turn escapes on the frozen submission's 29 losses"):
        main()
