"""Synthetic official-rule oracle; no historical referee state enters inference."""
import chess


def contracts(native, seed):
    from referee import FowBoard, fow_moves, observation
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_bounded.adapter import LedgerEnumerator

    definitions = [
        ('quiet', '4k3/8/8/8/8/8/8/R3K3 w - - 0 1', ['e1d1', 'e8d8', 'a1a2', 'd8c8']),
        ('capture', '4k3/8/8/8/8/8/r7/R3K3 w - - 0 1', ['a1a2', 'e8d8']),
        ('castle', '4k2r/8/8/8/8/8/8/4K3 w k - 0 1', ['e1d1', 'e8g8']),
        ('ep', '4k3/8/8/8/4p3/8/3P4/4K3 w - - 0 1', ['d2d4', 'e4d3']),
        ('new-visibility', '4k3/7p/8/8/8/8/P6P/4K3 w - - 0 1', ['a2a3', 'h7h5']),
    ]
    for piece in 'qrbn':
        definitions.append(('promote-'+piece, '4k3/8/8/8/8/8/p7/4K3 w - - 0 1', ['e1d1', 'a2a1'+piece]))
    records = []
    totals = [0, 0, 0, 0]

    def fen(b):
        return b.fen(en_passant='fen')

    for index, (name, start, sequence) in enumerate(definitions):
        for mirror in (False, True):
            board = FowBoard(start)
            side = chess.BLACK
            moves = [chess.Move.from_uci(m) for m in sequence]
            if mirror:
                board = FowBoard(board.mirror().fen(en_passant='fen'))
                side = chess.WHITE
                moves = [chess.Move(chess.square_mirror(m.from_square), chess.square_mirror(m.to_square), m.promotion) for m in moves]
            initial = fen(board)
            history = PrivateHistory(side)
            history.accept(observation(board, side))
            private_events = []
            oracle = {initial}
            for move in moves:
                mover = board.turn
                assert move in fow_moves(board), (name, mirror, move)
                board.push(move)
                text = observation(board, side)
                obs = history.accept(text)
                private_events.append((move if mover == side else None, obs))
                following = set()
                for root in oracle:
                    previous = FowBoard(root)
                    legal = list(fow_moves(previous))
                    candidates = [move] if mover == side and move in legal else [] if mover == side else legal
                    for candidate in candidates:
                        child = previous.copy(stack=False)
                        child.push(candidate)
                        if observation(child, side) == text:
                            following.add(fen(child))
                oracle = following
                assert oracle and len(oracle) < 4096
            results = []
            for enabled, steps, interrupted in [(False, 4096, False), (True, 4096, False),
                    (True, 1, False), (True, 2, True)]:
                enum = LedgerEnumerator(side, seed+index, initial_fens=[initial], capacity=4096)
                if enabled:
                    enum.native.enable_forced_fusion()
                    try:
                        enum.native.enable_forced_fusion()
                    except ValueError:
                        pass
                    else:
                        raise AssertionError('Duplicate enable accepted')
                for j, (move, obs) in enumerate(private_events):
                    enum.append(move, obs)
                    if interrupted and j == 0:
                        assert enum.native.advance(1., 1) == 1
                before = (enum.native.stats(), enum.native.forced_fusion_stats())
                assert enum.native.advance(0., 4096) == 0
                assert before == (enum.native.stats(), enum.native.forced_fusion_stats())
                calls = 0
                while not enum.native.finished():
                    done = enum.native.advance(1., steps)
                    assert 1 <= done <= steps
                    assert enum.native.audit_queue()
                    calls += 1
                    assert calls < 100000
                actual = set(enum.native.get_by_index(list(range(enum.native.size()))))
                assert actual == oracle, (name, mirror, enabled, steps, len(actual), len(oracle))
                assert not enum.native.stats()[4]
                stats = enum.native.forced_fusion_stats()
                assert stats[0] == enabled and stats[1] == stats[2]+stats[3]
                if enabled:
                    totals = [a+b for a,b in zip(totals, stats[1:])]
                    if steps == 1:
                        assert stats[1] == 0 and stats[4] > 0
                else:
                    assert stats == (False, 0, 0, 0, 0)
                try:
                    enum.native.enable_forced_fusion()
                except ValueError:
                    pass
                else:
                    raise AssertionError('Late enable accepted')
                results.append(dict(enabled=enabled, steps=steps, appendDuringTransfer=interrupted,
                    worlds=len(actual), calls=calls, fusion=list(stats)))
            records.append(dict(case=name, mirrored=mirror, oracleWorlds=len(oracle), comparisons=results))
    assert totals[0] > 0 and totals[1] > 0 and totals[2] > 0 and totals[3] > 0
    return dict(passed=True, cases=records, totals=dict(zip(('probes','accepted','rejected','deferred'), totals)),
        newGames=0, actualHiddenBoardsUsed=False,
        scope='18 synthetic official-rule cases, four schedules each; completed untruncated exact sets, deadline/work boundaries, lifecycle, castling, en passant, captures, promotion, new visibility and color reflection')
