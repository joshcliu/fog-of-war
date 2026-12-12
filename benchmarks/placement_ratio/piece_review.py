"""Attribute the sealed game's hidden occupancy forecast error to each enemy piece type."""
from collections import defaultdict
from pathlib import Path
import gzip
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.placement_ratio import study
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
import chess
import numpy as np


def grade():
    out = study.OUT
    archive = read(out/"sealed.json")
    receipts = []
    for g in archive["receipts"]:
        predictions = out/f"forecast-{g['i']:03d}.json.gz"
        game = ROOT/g["source"]/"replay.json"
        assert sha(predictions)==g["sha256"] and sha(game)==g["replay"]
        with gzip.open(predictions,"rt") as f:
            forecasts = {row["ply"]:row for row in json.load(f)}
        all_squares = defaultdict(list)
        white = g["color"]=="white"
        for ply, board in study.facts(read(game)):
            r = forecasts.pop(ply,None)
            if r is None:
                continue
            prob = np.asarray(r["occupancy"])
            for piece in chess.PIECE_TYPES:
                actual = np.array([board.piece_type_at(s)==piece and board.color_at(s)==(not white) for s in r["hidden"]])
                error = (prob[:,:,piece-1]-actual)**2
                all_squares[chess.piece_name(piece)].append(error.mean(axis=1))
        assert not forecasts
        receipts.append(dict(group=g["group"],opponent=g["opponent"],**{
            chess.piece_name(k):np.mean(all_squares[chess.piece_name(k)],axis=0).tolist()
            if all_squares[chess.piece_name(k)] else None for k in chess.PIECE_TYPES}))
    reductions = {chess.piece_name(k):study.reduce(receipts,chess.piece_name(k)) for k in chess.PIECE_TYPES}
    total = sum(reductions[chess.piece_name(k)]["improvement"] for k in range(1,6))
    assert abs(total-read(out/"review.json")["metrics"]["nonking"]["improvement"])<1e-12
    result = dict(byPiece=reductions, nonKingGain=total, forecasts=sha(out/"sealed.json"),
                  interpretation="Post hoc attribution of mean square error; identical held-out positions, grouping and frozen predictions to the original study.")
    save(out/"piece-contributions.json", result)
    for name,r in reductions.items():
        print(name,r["improvement"],r["interval"])

if __name__=="__main__":
    with compute_slot("attribute whole-board forecast gains over sealed positions"):
        grade()
