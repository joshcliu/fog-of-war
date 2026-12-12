"""Reconstruct Black's 16 possible boards in the first closed short-clock game."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import referee
from benchmarks.compute_slot import compute_slot

def review(folder):
    replay=json.loads(gzip.decompress((folder/"replay.json.gz").read_bytes()))
    frames=replay["frames"]
    trace=[json.loads(line) for line in gzip.decompress((folder/"black.jsonl.gz").read_bytes()).splitlines()]
    assert [r["decision"] for r in trace]==[1,2] and len(frames)==5
    boards=[referee.FowBoard()]
    for ply in range(1,4):
        children={}
        for board in boards:
            actions=referee.fow_moves(board) if board.turn else [chess.Move.from_uci(trace[0]["move"])]
            for m in actions:
                child=board.copy(stack=False)
                child.push(m)
                if referee.observation(child,chess.BLACK)!=frames[ply]["black"]:continue
                if referee.outcome(child,Counter()) is not None:continue
                children[child.fen(en_passant="fen",promoted=True)]=child
        boards=list(children.values())
    assert len(boards)==trace[-1]["positions"]
    counts=Counter()
    menu=None
    for board in boards:
        legal={m.uci() for m in referee.fow_moves(board)}
        if menu is None:menu=legal
        assert menu==legal
        for uci in legal:
            board.push_uci(uci)
            counts[uci]+=board.is_attacked_by(chess.WHITE,board.king(chess.BLACK))
            board.pop()
    actual=referee.FowBoard()
    for f in frames[1:4]:actual.push_uci(f["move"])
    assert actual.fen(en_passant="fen",promoted=True) in {b.fen(en_passant="fen",promoted=True) for b in boards}
    return dict(moves=[f["move"] for f in frames[1:]],source=trace[-1]["decisionSource"],
                compatible=len(boards),roots=trace[-1]["rootWorlds"],iterations=trace[-1]["iterations"],
                seenOnA4=frames[3]["black"][chess.A4],bank=trace[-1]["bank"],exposedBoards=dict(sorted(counts.items())))

if __name__=="__main__":
    with compute_slot("Review the reply model study's first safety game"):
        folder=Path(sys.argv[1])
        report=review(folder)
        print(json.dumps(report,indent=2))

