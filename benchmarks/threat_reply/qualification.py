"""Deterministic checks for schedule ownership, signed evaluations and Fog chess geometry."""
import chess
from benchmarks.tactical_frontier import frontier
from benchmarks.tactical_frontier.qualification import TinyTree
from benchmarks.threat_reply import scheduler


def children(moves):
    rows = []
    for i, uci in enumerate(moves, 10):
        move = chess.Move.from_uci(uci)
        rows.append((move.from_square, move.to_square, move.promotion or 0, i, False))
    return rows


def fixtures():
    frontier.reset()
    scheduler.reset()
    reply = scheduler.ThreatReply(frontier.Frontier())
    engine = TinyTree()
    white = chess.Board("4k3/8/8/8/8/8/8/R5K1 w - - 0 1")
    rows = children(["a1a8", "a1a7", "a1a6", "a1a5"])
    reply.observe(2, white, rows, [-.4, 0, 0, 0], True)
    assert not reply.threats  # White is us and the scheduler is for opposing attacks.
    reply.observe(2, white, rows, [.4, -.5, -.5, -.5], False)
    reply.observe(2, white, rows, [-.48, -.5, -.5, -.5], False)
    assert not reply.threats  # Outside the value band, then outside the top three.
    before = white.fen()
    reply.observe(2, white, rows, [-.48, -.5, 0, 0], False)
    assert reply.threats == {2: 10} and white.fen() == before and not white.move_stack
    for _ in range(4):
        assert reply.choose(1, 40, engine) == 40
    assert reply.threats == {2: 10}
    for _ in range(3):
        assert reply.choose(2, 40, engine) == 40
    assert reply.choose(2, 40, engine) == 10
    for fen, uci in [
        ("4r1k1/8/8/8/4b3/8/8/4K3 b - - 0 1", "e4d5"),
        ("8/p7/7K/8/8/8/8/6k1 b - - 0 1", "a7a6"),
        ("7k/P7/8/8/8/8/8/6K1 w - - 0 1", "a7a8q"),
        ("8/8/8/R3pP1k/8/8/8/4K3 w - e6 0 1", "f5e6"),
        ("5k2/8/8/8/8/8/8/4K2R w K - 0 1", "e1g1"),
    ]:
        board = chess.Board(fen)
        spec = children([uci])
        expected = uci != "a7a6"
        assert board.gives_check(chess.Move.from_uci(uci)) == expected
        reply.observe(4, board, spec, [.5], not board.turn)
        assert (reply.threats.pop(4, None) == 10) == expected
    reply.observe(0, white, [(*rows[0][:4], True)], [-1.], False)
    assert not reply.threats
    reply.observe(2, white, rows[:1], [0.], False)
    engine.expanded.add(10)
    reply.captures.pending[2] = 72
    for _ in range(3):
        assert reply.choose(2, 40, engine) == 40
    assert reply.choose(2, 40, engine) == 72
    assert scheduler.counts["redirected"] == scheduler.counts["stale"] == 1
    assert frontier.counts["replaced"] == 1
    engine.expanded.clear()
    reply.observe(2, white, rows[:1], [0.], False)
    for _ in range(3):
        assert reply.choose(2, 40, engine) == 40
    assert reply.choose(2, 10, engine) == 10 and scheduler.counts["alreadySelected"] == 1
