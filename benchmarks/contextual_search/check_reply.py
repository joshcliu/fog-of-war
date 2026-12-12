"""Compare the deployed Rust menu and value recursion with independent private-view arithmetic."""
from pathlib import Path
import argparse
import math
import random
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation
import chess
from benchmarks.submission_composition.study import read, save


def expected(view, side, keys, odds, head):
    chars = "PNBRQKpnbrqk?-#"
    board = view if side else "".join(view[s^56].swapcase() for s in range(64))
    scores = []
    for key in keys:
        flip = 0 if side else 56
        src, dst = (key&63)^flip, ((key>>6)&63)^flip
        mover = "PNBRQK".index(board[src])
        value = math.log(odds[src+64*dst])
        for anchor, center in enumerate((src,dst)):
            for j in range(9):
                x, y = center%8 + j%3-1, center//8+j//3-1
                token = board[x+8*y] if 0<=x<8 and 0<=y<8 else "#"
                value += head[((2*mover+anchor)*9+j)*15+chars.index(token)]
        scores.append(value)
    raw = [math.exp(v-max(scores)) for v in scores]
    return [.95*v/math.fsum(raw) + .05/len(raw) for v in raw]


def check(native, odds, head):
    native.EqEngine.enable_private_replies()
    boards = [FowBoard()]
    hidden = FowBoard()
    hidden.set_piece_at(chess.A6, hidden.remove_piece_at(chess.B8)); boards.append(hidden)
    boards += [FowBoard(b.mirror().fen()) for b in boards]
    line = FowBoard()
    for move in ("e2e4","d7d5","e4d5","g8f6","g1f3"):
        line.push_uci(move)
        boards.append(line.copy())
    results = []
    max_error = 0.
    for board in boards:
        state = random.Random(222116001).getstate()[1]
        engine = native.EqEngine(list(state[:-1]),state[-1])
        rid = engine.add_root_from_fen(board.fen(en_passant="fen"))
        side = board.turn
        engine.expand_node(rid, not side)
        keys, ids = engine.node_children(rid)
        assert set(keys)=={m.from_square+(m.to_square<<6)+((m.promotion or 0)<<12) for m in fow_moves(board)}
        view = observation(board,side)
        target = expected(view,side,keys,odds,head)
        p = engine.private_reply_at(rid)
        assert len(keys)==len(p) and abs(sum(p)-1.)<1e-12
        error = max(abs(a-b) for a,b in zip(target,p))
        assert error < 1e-12,(board.fen(),error)
        max_error=max(error,max_error)
        vals = [math.sin(k+1) for k in keys]
        engine.seed_expansion(rid, vals, not side)
        for _ in range(3):
            free = engine.current_strategy(engine.node_infoset(rid),keys)
            wanted=sum(.5*(a+b)*v for a,b,v in zip(free,target,vals))
            assert abs(wanted-engine.root_node_values([rid],not side)[0])<1e-10
            engine.equilibrium_pass_reach_weighted([rid],not side,[1.])
        results.append((view,dict(zip(keys,p))))
    assert results[0]==results[1] and results[2]==results[3]
    used,missing=native.EqEngine.reply_counts()
    assert used>0 and not missing
    return dict(boards=len(boards),readouts=3*len(boards),invisiblePerturbations=2,
                maximumProbabilityError=max_error,used=used,missing=missing)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    for key in ("native","odds","head","out"):cli.add_argument(key,type=Path)
    args=cli.parse_args()
    sys.path.insert(0,str(args.native.resolve()))
    import fow_rust
    save(args.out,check(fow_rust,read(args.odds),read(args.head)["weights"]))

