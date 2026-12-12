"""Native-child oracle and paired microbenchmark for exact material seeding."""
import json
from pathlib import Path
import random
import statistics
import sys
import time

def run(package):
    sys.path[:0] = [str(package), str(package/'correctness/native'),
                   str(package/'correctness/source/src'), str(package/'runtime/site-packages')]
    import chess
    import fow_bounded as b
    import fow_rust
    from fow_chess.cfr import leaf_eval as leaf
    from fow_chess.rules import ChessRules
    assert not b.ENABLE_FAST_MATERIAL
    rules = ChessRules()
    fens = [chess.STARTING_FEN,
        'r3k2r/ppp2ppp/2n5/3pp3/3PP3/2N5/PPP2PPP/R3K2R w KQkq - 0 8',
        'r3k2r/ppp2ppp/2n5/3pp3/3PP3/2N5/PPP2PPP/R3K2R b KQkq - 0 8',
        '4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 20',
        '4k3/8/8/8/3Pp3/8/8/4K3 b - d3 0 20',
        'r3k2r/1P6/8/8/8/8/6p1/R3K2R w KQkq - 0 30',
        'r3k2r/1P6/8/8/8/8/6p1/R3K2R b KQkq - 0 30',
        '8/8/8/8/8/4k3/4Q3/4K3 w - - 0 40',
        'r3k2r/8/8/8/8/8/4r3/R3K2R w KQkq - 0 20',
        '4k3/8/8/8/8/8/4r3/4K3 b - - 0 20']
    rng = random.Random(131820051)
    pairs = []; engines = []; categories = set()
    for fen in fens:
        state = rng.getstate()[1]
        eng = fow_rust.EqEngine(list(state[:624]), state[624]); engines.append(eng)
        eng.set_private_castling(True); rid = eng.add_root_from_fen(fen)
        todo = [rid]
        for node in todo:
            if eng.node_is_terminal(node): continue
            parent = rules.board_from_fen(eng.node_fen(node))
            children = eng.expand_node(node, True)
            for frm, to, promo, cid, terminal, tv, wk, bk in children:
                move = rules.make_move(frm, to, promo)
                if parent.is_castling(move): categories.add('castling')
                if parent.is_en_passant(move): categories.add('en_passant')
                if promo: categories.add('promotion')
                if terminal: categories.add('terminal')
                if not terminal: pairs.append((eng, parent, move, cid))
            if node == rid: todo.extend([x[3] for x in children[:4]])
    assert categories == {'castling','en_passant','promotion','terminal'}, categories
    checks = 0
    for aware in (False, True):
        leaf.set_king_aware_leaf(aware)
        for scale in (500., 1000.):
            leaf.set_tanh_scale_cp(scale)
            for floor in (1., .5):
                leaf.set_king_band_floor(floor)
                for eng, parent, move, cid in pairs:
                    old = rules.board_from_fen(eng.node_fen(cid))
                    new = parent.copy(stack=False); new.push(move)
                    # The leaf observes only placement and side to move; FOW EP
                    # metadata may legitimately differ from standard legality.
                    assert old.board_fen() == new.board_fen() and old.turn == new.turn
                    for side in (False, True):
                        assert b.fast_material_child(parent,move,side) == rules.material_leaf_eval(old,side)
                        checks += 1
    leaf.set_king_aware_leaf(True); leaf.set_tanh_scale_cp(500.); leaf.set_king_band_floor(1.)
    totals = [0.,0.]; times = [[],[]]
    for repeat in range(10):
        for fast in ((0,1) if repeat % 2 == 0 else (1,0)):
            started=time.monotonic(); total=0.
            for eng,parent,move,cid in pairs:
                total += (b.fast_material_child(parent,move,True) if fast else
                    rules.material_leaf_eval(rules.board_from_fen(eng.node_fen(cid)),True))
            times[fast].append(time.monotonic()-started); totals[fast]=total
    assert totals[0] == totals[1]
    speedup=statistics.median(times[0])/statistics.median(times[1])
    assert speedup >= 1.5, ('insufficient material-seeding speedup',speedup)
    return dict(passed=True,checks=checks,childPositions=len(pairs),categories=sorted(categories),
                oldSeconds=times[0],newSeconds=times[1],medianSpeedup=speedup,defaultOff=True)

if __name__=='__main__':
    result=run(Path(sys.argv[1]).resolve())
    with Path(sys.argv[2]).open('x') as f: json.dump(result,f,indent=2)
