"""Compare both tree expansion entry points and the policy readout to the private Python oracle."""
import math
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation
from research.private_action_returns import History
from research.visible_reply_prior import reply_weights
from benchmarks.submission_composition.study import save


def move_key(move):
    return move.from_square | move.to_square << 6 | (move.promotion or 0) << 12


def check(engine_cls):
    engine_cls.enable_visible_slip()
    home = FowBoard()
    hidden = FowBoard()
    hidden.set_piece_at(chess.A6, hidden.remove_piece_at(chess.B8))
    positions = [home, hidden]
    for fen in ("4k3/8/8/8/8/8/4r3/4K2R w K - 0 1",
                "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1",
                "3k4/P7/8/8/8/8/8/3K4 w - - 0 1",
                "8/8/8/8/4k3/4K3/8/3R4 w - - 0 1"):
        positions.append(FowBoard(fen))
    rng = random.Random(379833014)
    for _ in range(6):
        board = FowBoard()
        for ply in range(64):
            moves = sorted(fow_moves(board), key=move_key)
            if not moves: break
            if ply % 3 == 0: positions.append(board.copy())
            board.push(rng.choice(moves))
            if not all(board.kings & board.occupied_co[c] for c in (True, False)): break
    positions += [FowBoard(b.mirror().fen(en_passant="fen")) for b in positions]
    reports = []
    filtered = subsets = terminal_wins = 0
    special = set()
    for board in positions:
        side = board.turn
        view = observation(board, side)
        history = History(side)
        history.observe(view)
        moves = {move_key(m):m for m in fow_moves(board)}
        state = random.Random(33).getstate()[1]
        eng = engine_cls(list(state[:-1]),state[-1])
        root = eng.add_root_from_fen(board.fen(en_passant="fen"))
        eng.expand_node(root, not side)
        keys, ids = eng.node_children(root)
        assert set(keys) == set(moves), board.fen()
        mask = sum(1 << i for i,c in enumerate(view) if c != "?")
        masks = [sum(1 << i for i,c in enumerate(view) if c == char) for char in "PNBRQKpnbrqk"]
        ordered = [moves[k] for k in keys]
        target = reply_weights(history, ordered)
        actual = eng.private_reply_at(root)
        assert len(actual) == len(keys) and max(abs(x-y) for x,y in zip(actual,target)) < 1e-12, board.fen()
        filtered += int(any(p == 0 for p in actual))
        reports.append((view,dict(zip(keys,actual))))
        for move, p in zip(ordered, actual):
            if board.is_castling(move): special.add("castle")
            if board.is_en_passant(move): special.add("en-passant")
            if move.promotion: special.add("promote")
            if board.piece_type_at(move.to_square) == chess.KING:
                assert p > 0
                terminal_wins += 1
        # Terminal values have the perspective side's sign, here the opposing seat.
        values = [-1. if board.piece_type_at(m.to_square)==chess.KING else math.sin(k) for m,k in zip(ordered,keys)]
        eng.seed_expansion(root, values, not side)
        for _ in range(3):
            free = eng.current_strategy(eng.node_infoset(root), keys)
            expected = sum((.875*p+.125*q)*v for p,q,v in zip(free,target,values))
            assert abs(expected-eng.root_node_values([root],not side)[0]) < 1e-10, board.fen()
            eng.equilibrium_pass_reach_weighted([root], not side, [1.])
        # The Python mirror may attach a subset of represented replies or attach them in a new order.
        # Deliberately supply an all-losing subset when the full private menu contains one.
        indices = [i for i,p in enumerate(target) if p == 0] or list(range(len(keys)-1,-1,-2))
        selected = [keys[i] for i in indices]
        eng.link_children(root, selected, [ids[i] for i in indices])
        eng.set_private_reply(root,mask,masks)
        target = reply_weights(history,[moves[k] for k in selected])
        assert max(abs(x-y) for x,y in zip(eng.private_reply_at(root),target)) < 1e-12
        subsets += 1
    mid = len(reports)//2
    assert reports[0]==reports[1] and reports[mid]==reports[mid+1]
    menus, changes, missing = engine_cls.visible_counts()
    assert filtered and changes and not missing and terminal_wins and len(special)==3
    return dict(boards=len(positions), changedMenus=filtered, subsetChecks=subsets, hiddenTwins=2,
                terminalWins=terminal_wins, specialMoves=sorted(special), missing=missing, menus=menus)


if __name__ == "__main__":
    sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
    from fow_rust import EqEngine
    save(Path(sys.argv[2]), check(EqEngine))
