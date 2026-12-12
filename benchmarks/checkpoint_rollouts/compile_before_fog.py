"""Compile private-response safety bounds for all legal moves at the one studied position."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation
from benchmarks.checkpoint_rollouts.before_fog import safety
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import save,sha

if __name__=="__main__":
    with compute_slot("compile full legal table for single private opening"):
        b=FowBoard()
        for m in ("e2e4","d7d5","e4d5","d8d5"):
            b.push_uci(m)
        book={m.uci():safety(b,m.uci()) for m in fow_moves(b)}
        p=ROOT/"results/local-before-fog-opening-table.json"
        save(p,dict(fen=b.fen(en_passant="fen"),view=observation(b,b.turn),bounds=book,source=sha(Path(__file__).with_name("before_fog.py"))))
        print(len(book),sha(p))
