"""Certify location persistence against actual referee transitions."""
import argparse
import json
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]


def main():
    p = argparse.ArgumentParser(); p.add_argument('--seed', required=True, type=int); a = p.parse_args()
    import chess
    from referee import FowBoard, observation, fow_moves
    from benchmarks.misty_location_memory.ledger import Ledger
    from benchmarks.misty_location_memory.policy import choose
    from benchmarks.misty_hidden_captor.policy import choose as parent_choose
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    rng = random.Random(a.seed); transitions = retained = assertions = 0
    for game in range(128):
        board = FowBoard(); ledgers = {side: Ledger(side) for side in (True, False)}
        for side, ledger in ledgers.items(): ledger.observe(observation(board, side), 0, end=time.monotonic()+.02)
        for ply in range(1, 65):
            legal = list(fow_moves(board))
            if not legal or board.king(True) is None or board.king(False) is None: break
            captures = [m for m in legal if board.is_capture(m)]
            board.push(rng.choice(captures if captures and rng.random() < .7 else legal)); transitions += 1
            for side, ledger in ledgers.items():
                report = ledger.observe(observation(board, side), ply, end=time.monotonic()+.02)
                assert report['completed']
                fact = ledger.snapshot()
                if fact:
                    piece = board.piece_at(fact['square'])
                    assert piece and piece.color != side and piece.piece_type in fact['types']
                    assert fact['certifiedThroughPly'] == ply
                    assertions += 1; retained += fact['sourcePly'] < ply
    assert transitions >= 1000 and retained > 0

    # A known rook vacating during castling does NOT certify a hidden king stayed.
    board = FowBoard('4k2r/8/8/8/8/8/8/K6R b k - 0 1')
    ledger = Ledger(True); ledger.current = observation(board, True); ledger.ply = 1
    ledger.fact = dict(square=chess.E8, squareName='e8', types=[chess.KING], sourcePly=0)
    assert ledger.current[chess.H8] == 'r' and ledger.current[chess.E8] == '?'
    board.push_uci('e8g8'); assert observation(board, True)[chess.H8] == '-'
    ledger.observe(observation(board, True), 2, end=time.monotonic()+.02)
    assert ledger.fact is None

    # Concrete branch: a hidden Qe5 remains while the observed e3 ROOK moves e2.
    trace = json.loads((ROOT/'results/macos-misty-hidden-captor-integration-2026-11-03-v1/rollout-6-on/continuation.json').read_text())
    case = trace['case']; wire, own = private_fixture(ROOT/case['replay'], case['color'])
    h = PrivateHistory(True); ledger = Ledger(True); recent = []
    for ply in range(case['ply']+1):
        h.accept(wire[ply]); ledger.observe(wire[ply], ply, end=time.monotonic()+.02)
        if ply in own and ply < case['ply']: recent = (recent+[own[ply]])[-12:]
    for frame in trace['frames']:
        if frame['ply'] > 80: break
        if frame['ply'] % 2: recent = (recent+[frame['move']])[-12:]
        h.accept(frame['white']); ledger.observe(frame['white'], frame['ply'], end=time.monotonic()+.02)
    assert h.ply == 80 and ledger.fact is not None, ledger.snapshot()
    assert ledger.fact['square'] == chess.E5
    assert ledger.fact['otherMover'] == 'e3' and chess.QUEEN in ledger.fact['types']
    legal = h.legal_moves()
    parent, _ = parent_choose(h, legal, recent, enabled=True, end=time.monotonic()+.02)
    off, _ = choose(h, legal, ledger, recent, enabled=False, end=time.monotonic()+.02)
    on, report = choose(h, legal, ledger, recent, enabled=True, end=time.monotonic()+.02)
    assert off == parent and report['locationMemory']['applied']
    board = FowBoard(next(f['board'] for f in trace['frames'] if f['ply'] == 80))
    def exposed(move):
        after = board.copy(stack=False); after.push(move)
        return any(m.to_square == after.king(True) for m in fow_moves(after))
    assert exposed(parent) and not exposed(on)
    # Deadline cannot publish an old certificate under the next endpoint.
    ledger.observe(h.current, 81, end=0., now=lambda: 1.)
    assert ledger.fact is None and ledger.ply == 81
    print(json.dumps(dict(passed=True, transitions=transitions, factAssertions=assertions,
        retainedAssertions=retained, castlingExcluded=True, expiredCertificateCleared=True,
        defaultOffParity=True, development=dict(parent=parent.uci(), candidate=on.uci()),
        strengthEvidence=False)), flush=True)


if __name__ == '__main__': main()
