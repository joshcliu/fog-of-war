"""One fresh-seed rebuild from the known initial state and a private prefix.

Development feasibility only. No checkpoint ladder, fabricated worlds, opponent
moves, live controller mutation, or retries after a failed seed.
"""
import hashlib
import json
import time


def load_prefix(feature, seed, capacity):
    import chess
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator
    side = feature['side'] == 'white'
    history = PrivateHistory(side)
    task = LedgerEnumerator(side, seed, capacity=capacity)
    assert len(feature['observations']) == feature['ply'] + 1
    for ply, wire in enumerate(feature['observations']):
        obs = history.accept(wire)
        if ply:
            own = (ply % 2 == 1) == side
            move = chess.Move.from_uci(feature['ownMoves'][str(ply-1)]) if own else None
            task.append(move, obs)
    assert history.ply == feature['ply'] and len(task.events) == feature['ply']
    if 'expectedDigest' in feature:
        assert task.digest == feature['expectedDigest'], 'Private transcript identity mismatch'
    return task, history


def contracts(plan):
    import chess
    from referee import FowBoard, observation, fow_moves
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator
    records = []
    for side in (True, False):
        # Includes a real en-passant capture; oracle always uses Fog rules.
        moves = ['e2e4', 'a7a6', 'e4e5', 'd7d5', 'e5d6']
        board = FowBoard(); wires = [observation(board, side)]; own = {}
        oracle = {board.fen(en_passant='fen')}
        for ply, uci in enumerate(moves):
            mover = board.turn; move = chess.Move.from_uci(uci)
            if mover == side: own[str(ply)] = uci
            board.push(move); wire = observation(board, side); wires.append(wire)
            nxt = set()
            for fen in oracle:
                b = FowBoard(fen)
                choices = [move] if mover == side else list(fow_moves(b))
                for m in choices:
                    if m not in fow_moves(b): continue
                    b.push(m)
                    if observation(b, side) == wire: nxt.add(b.fen(en_passant='fen'))
                    b.pop()
            oracle = nxt
            assert oracle
        feature = dict(side='white' if side else 'black', ply=len(moves),
                       observations=wires, ownMoves=own)
        task, history = load_prefix(feature, plan['contractSeed']+int(side), plan['capacity'])
        task.advance(time.monotonic()+5)
        assert task.native.finished() and not task.native.stats()[4]
        got = set(task.iter_positions())
        assert got == oracle, (side, len(got), len(oracle))
        task.validate(task.snapshot)
        assert task.native.audit_queue()
        records.append(dict(side=feature['side'], worlds=len(got),
            supportSha256=hashlib.sha256('\n'.join(sorted(got)).encode()).hexdigest()))
        # Appending any new endpoint immediately invalidates publication.
        old = task.snapshot
        m = next(iter(fow_moves(board)))
        mover = board.turn; board.push(m)
        task.append(m if mover == side else None, history.accept(observation(board, side)))
        try: task.validate(old)
        except (ValueError, AttributeError): pass
        else: raise AssertionError('Stale endpoint remained publishable')
    return dict(passed=True, cases=records, independentFogOracle=True,
                staleEndpointRejected=True, containsEnPassant=True)


def probe(plan, feature):
    from referee import FowBoard, observation, fow_moves
    start = time.monotonic()
    task, history = load_prefix(feature, feature['recoverySeed'], plan['capacity'])
    prepared = time.monotonic()-start
    milestones = []; first = None; slices = 0
    for budget in plan['cumulativeSeconds']:
        deadline = start+budget
        while time.monotonic() < deadline and not task.native.finished():
            # Unlike LedgerEnumerator.advance, inspect between 5ms slices so
            # time-to-first-current-witness includes all preceding replay work.
            task.advance(min(deadline, time.monotonic()+.005)); slices += 1
            if task.size and first is None: first = time.monotonic()-start
            if task.size >= plan['targetWorlds']: break
        task.advance(time.monotonic())  # publish current endpoint without work
        task.validate(task.snapshot)
        elapsed = time.monotonic()-start
        assert elapsed <= budget+plan['elapsedSlackSeconds'], ('replay deadline', elapsed, budget)
        stats = task.native.stats()
        milestones.append(dict(budgetSeconds=budget, elapsedSeconds=elapsed,
            currentWorlds=task.size, pending=stats[0], complete=stats[3],
            truncated=stats[4], dropped=task.native.scheduling_stats()[2],
            transitions=stats[6], snapshot=task.snapshot.__dict__))
        if task.size >= plan['targetWorlds'] or task.native.finished(): break
    replay_seconds = time.monotonic()-start
    # Full BTree index verification is an offline diagnostic, not a production
    # replay operation. Never charge it to a milestone or run it between slices.
    audit_start = time.monotonic()
    assert task.native.audit_queue()
    queue_audit_seconds = time.monotonic()-audit_start
    fens = task.native.get_by_index(list(range(min(plan['targetWorlds'], task.size))))
    expected = {m.uci() for m in history.legal_moves()}
    for fen in fens:
        b = FowBoard(fen)
        assert observation(b, task.side) == history.current
        assert {m.uci() for m in fow_moves(b)} == expected
    return dict(passed=True, id=feature['id'], recoverySeed=feature['recoverySeed'],
        endpoint=feature['ply'], digest=task.digest, preparationSeconds=prepared,
        firstWitnessSeconds=first, milestones=milestones, slices=slices,
        replaySeconds=replay_seconds, offlineQueueAuditSeconds=queue_audit_seconds,
        queueAuditOutsideReplayTimer=True,
        currentWitnesses=fens, allWitnessesHaveCurrentViewAndLegalActions=True,
        privateHistoryOnly=True, freshSeedAttempts=1, capacity=plan['capacity'],
        enumeratorChecksEntirePrefix=True, approximate=bool(task.native.stats()[4]),
        newGames=0, strengthEvidence=False)
