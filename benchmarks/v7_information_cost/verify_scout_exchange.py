"""Cross-check the native exchange audit with the course referee on sampled boards."""
from contextlib import closing
import ctypes
from random import Random
from pathlib import Path

from benchmarks.v7_information_cost import scout_exchange as audit

study = audit.study
referee = study.price.referee
value = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 0}


def material(board, side):
    return sum(weight * (len(board.pieces(piece, side)) - len(board.pieces(piece, not side)))
               for piece, weight in value.items())


def safe(board, side):
    king = board.king(side)
    return king is not None and board.king(not side) is not None and not board.is_attacked_by(not side, king)


def exposure(board, action):
    side = board.turn
    start = material(board, side)
    sight = referee.observation(board, side)
    choice = board.parse_uci(action)
    after = board.copy(stack=False)
    after.push(choice)
    exposed = []
    if safe(after, side) and after.halfmove_clock < 100:
        for take in referee.fow_moves(after):
            if not after.is_capture(take):
                continue
            taken = after.copy(stack=False)
            taken.push(take)
            if not safe(taken, not side) or taken.halfmove_clock >= 100:
                continue
            recovered = material(taken, side)
            if start - recovered < 3:
                continue
            for reply in referee.fow_moves(taken):
                if reply.to_square == take.to_square and taken.is_capture(reply):
                    end = taken.copy(stack=False)
                    end.push(reply)
                    if safe(end, side):
                        recovered = max(recovered, material(end, side))
            if start - recovered >= 3:
                exposed.append(take)
    return (bool(exposed), any(m.to_square == choice.to_square for m in exposed),
            any(sight[m.from_square] == "?" for m in exposed))


def run():
    source = audit.OUT / "result.json"
    library = audit.OUT / "exchange.so"
    summary = audit.base.read(source)
    assert audit.base.hash_file(library) == summary["library"]
    receipt = audit.OUT / "independent-sample.json"
    with audit.base.compute_slot("Verify private scouting exchanges against course referee"):
        rng = Random(20261122)
        checks = []
        for case in audit.base.read(study.OUT / "sealed.json")["cases"]:
            if case["choice"] == case["native"]:
                continue
            frames = study.frames_of(case)
            actual = referee.FowBoard()
            for frame in frames[1:case["ply"] + 1]:
                actual.push(actual.parse_uci(frame["move"]))
            with closing(study.expert_work.pool_from_private(case, frames, library)) as pool:
                boards = pool.sample(32, rng) + [actual]
                measure = pool.lib.compare_exchanges
                measure.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_uint64)]
                measure.restype = ctypes.c_int
                positives = [0, 0]
                for board in boards:
                    pool.reset(board)
                    counts = (ctypes.c_uint64 * 9)()
                    actions = (case["native"], case["choice"])
                    assert measure(pool.handle, actions[0].encode(), actions[1].encode(), counts) == 0
                    assert counts[0] == 1
                    for arm, action in enumerate(actions):
                        observed = exposure(board, action)
                        assert observed == tuple(counts[i + arm] for i in (1, 5, 7)), (case["id"], action, board.fen())
                        positives[arm] += observed[0]
                checks.append(dict(id=case["id"], boards=len(boards), positives=positives))
        assert len(checks) == len(summary["cases"]) == 4
        result = dict(nativeAudit=audit.base.hash_file(source), verifier=audit.base.hash_file(Path(__file__)),
                      boardsPerCase="32 uniform draws and the replay board", seed=20261122, cases=checks)
        if receipt.exists():
            assert result == audit.base.read(receipt)
        else:
            audit.base.save(receipt, result)
        print(checks)


if __name__ == "__main__":
    run()
