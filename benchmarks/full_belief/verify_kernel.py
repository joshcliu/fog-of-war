"""Independent MIT referee equivalence on games and explicit Fog of War special cases."""
import random
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves
from benchmarks.full_belief.menus import Kernel, reference


def check(library):
    kernel=Kernel(library)
    rng=random.Random(881114)
    cases = ["4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 22",
             "4k3/8/8/8/8/8/8/R3K2R w KQ - 0 1",
             "r3k2r/8/8/8/8/8/8/4K3 b kq - 0 1",
             "1r2k3/P7/8/8/8/8/7p/4K3 w - - 0 1",
             "4k3/8/8/8/8/8/4q3/4K3 w - - 0 1"]
    for _ in range(12):
        board=FowBoard()
        for _ in range(80):
            choices=list(fow_moves(board))
            if not choices or board.king(board.turn) is None:
                break
            cases.append(board.fen(en_passant="fen"))
            board.push(rng.choice(choices))
    n=0
    for fen in cases:
        board=FowBoard(fen)
        menu=[m.uci() for m in fow_moves(board)]
        menu+=["a1h8","e1c1","e8g8","e5d6","a7b8n","a2a3q"]
        got=kernel.evaluate([fen],menu)[0].tolist()
        expected=reference(board,menu)
        assert got==expected,(fen,[(m,g,e) for m,g,e in zip(menu,got,expected) if g!=e])
        n+=len(menu)
    return len(cases),n


if __name__=="__main__":
    print(check(Path(sys.argv[1])))
