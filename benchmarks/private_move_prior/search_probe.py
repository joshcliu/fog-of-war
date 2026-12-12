"""Prepared private-root search diagnostic, not a reconstructed main belief."""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import random
import time


def stream(seed, name):
    return random.Random(int.from_bytes(hashlib.sha256(f'{seed}:{name}'.encode()).digest(), 'big'))


def sample_roots(worlds, weights, seed, weighted):
    """Keep sixteen common uniform roots and use coupled draws for the rest."""
    assert worlds == sorted(set(worlds)) and len(worlds) > 32
    assert len(weights) == len(worlds) and all(w > 0 for w in weights)
    assert abs(sum(weights)-1) < 1e-9
    chosen = stream(seed, 'common').sample(range(len(worlds)), 16)
    remaining = {i: weights[i] if weighted else 1. for i in range(len(worlds)) if i not in chosen}
    draws = stream(seed, 'remainder')
    for _ in range(16):
        keys = list(remaining); target = draws.random()*sum(remaining.values())
        chosen_index = keys[-1]
        for key in keys:
            target -= remaining[key]
            if target < 0:
                chosen_index = key; break
        chosen.append(chosen_index); del remaining[chosen_index]
    assert len(set(chosen)) == 32
    return [worlds[i] for i in chosen]


@dataclass(frozen=True)
class Snapshot:
    endpoint: int
    digest: str
    generation: int
    size: int
    coverage: str = 'prepared one-step forecast support; not full main belief'


class PreparedSupport:
    uses_rust_state = True

    def __init__(self, worlds, roots, endpoint, digest):
        self.worlds = tuple(worlds); self.roots = tuple(roots); self.size = len(worlds)
        assert len(set(worlds)) == len(worlds) and set(roots) <= set(worlds)
        self.snapshot = Snapshot(endpoint, digest, 0, len(worlds))
        self.armed = True
        self.calls = []

    def validate(self, snapshot):
        if snapshot != self.snapshot:
            raise ValueError('Stale prepared support')

    def sample_root_fens(self, *, n, rng, **_):
        indexes = rng.sample(range(self.size), min(n, self.size))
        self.calls.append(dict(n=n, selectedSearchRoots=self.armed))
        if self.armed:
            assert n == 32
            self.armed = False
            return list(self.roots)
        return [self.worlds[i] for i in indexes]

    def iter_positions(self):
        return iter(self.worlds)


def execute(plan, fixture, root_seed, search_seed, mode):
    import chess
    import fow_bounded as runtime
    from benchmarks.misty_idle_budget.policy import Controller
    from benchmarks.misty_bridge.adapter import decode
    from fow_chess.selfplay import PerspectiveView
    from research.move_prior.forecast import digest
    weights = fixture['weights']
    if mode == 'flat':
        weights = [1/len(weights)]*len(weights)
    selected = sample_roots(fixture['worlds'], weights, root_seed, mode in ('weighted', 'flat'))
    side = fixture['side'] == 'white'
    c = Controller(side, search_seed)
    try:
        for ply, obs in enumerate(fixture['observations']):
            if str(ply-1) in fixture['ownMoves']:
                c.own = chess.Move.from_uci(fixture['ownMoves'][str(ply-1)])
            c.accept([obs])
        assert c.history.ply == fixture['ply'] and c.history.current == fixture['observations'][-1]
        legal = c.history.legal_moves()
        assert sorted(m.uci() for m in legal) == fixture['legal']
        # The queued native main belief is intentionally not advanced. Only
        # this isolated probe substitutes a sealed, explicitly labelled support.
        support = PreparedSupport(fixture['worlds'], selected, fixture['ply'], digest(fixture))
        engine = c.strategy._engine; engine.enumerator = support
        visible, pieces = decode(c.history.current)
        view = PerspectiveView(side, legal, visible, pieces, 180000, 2000)
        c.strategy._iterations = plan['iterations']
        c.strategy.set_time_budget(plan['searchSeconds'])
        start = time.monotonic(); error = None; move = None
        previous = runtime.checkpoint
        def checkpoint(solution):
            previous(solution)
            if mode == 'cancel' and solution.iterations >= 1:
                runtime.CURRENT.search_deadline = time.monotonic()-.001
        runtime.checkpoint = checkpoint
        if mode == 'one':
            c.strategy._iterations = 1
        try:
            with runtime.Turn(start+plan['searchSeconds']+.15, start+plan['searchSeconds'],
                              support.snapshot.endpoint, support.snapshot.digest) as turn:
                turn.enumerator = support; turn.perspective = side; turn.legal_moves = tuple(legal)
                turn.private_king = next((sq for sq,p in pieces.items() if p==chess.Piece(chess.KING,side)),None)
                try:
                    move = c.strategy.pick_move(view)
                    turn.phase = 'commit'; runtime.check()
                    home = 0 if side else 56
                    if move.from_square == home+4 and pieces.get(move.from_square) == chess.Piece(chess.KING,side) and move.to_square in (home, home+7):
                        move = chess.Move(home+4, home+(2 if move.to_square==home else 6))
                    move = runtime.finish_king_guard(move)
                except runtime.BudgetExpired as exc:
                    error = str(exc); move = runtime.retained_move()
                if move is None or move not in legal:
                    raise ValueError('Prepared-root probe failed to return a current legal move')
                solution = engine.last_solution
                row = dict(move=move.uci(), policyAction=c.strategy.last_policy_action,
                    iterations=solution.iterations if solution else 0,
                    policy={m.uci():p for m,p in solution.strategy_at_root.items()} if solution else {},
                    values={m.uci():v for m,v in solution.action_values_at_root.items()} if solution else {},
                    nodes=solution.total_tree_nodes if solution else 0,
                    roots=engine.last_root_fens if solution else [],
                    interrupted=turn.interrupted, error=error, kingGuard=turn.king_guard,
                    rng=repr(engine.rng.getstate()), completedStage=turn.completed_move.stage if turn.completed_move else None)
        finally:
            runtime.checkpoint = previous
        row.update(seconds=time.monotonic()-start, selected=selected, mode=mode,
            rootSeed=root_seed, searchSeed=search_seed, fixtureDigest=digest(fixture),
            legal=fixture['legal'], rootCalls=support.calls,
            evaluatorFallbacks=engine._stockfish.fallback_count,
            evaluatorRestarts=engine._stockfish.restart_count,
            preparedSupport=True, mainBeliefReconstructed=False, strengthEvidence=False)
        if row['evaluatorFallbacks'] or row['evaluatorRestarts']:
            raise ValueError('Evaluator fallback/restart in prepared search')
        if mode not in ('one', 'cancel'):
            if solution is None:
                assert c.strategy.last_policy_action and c.strategy.last_policy_action.endswith(':pre')
            else:
                assert row['iterations'] == plan['iterations'] and not row['interrupted'] and error is None
        else:
            assert row['iterations'] == 1
        assert row['seconds'] <= plan['searchSeconds']+.25
        return row
    finally:
        c.close()


def fingerprint(row):
    return {k:row[k] for k in ('move', 'policyAction', 'iterations', 'policy', 'values',
                               'nodes', 'roots', 'rng')}
