"""Private-history-only worker for the opt-in supervised Misty recovery port.

The parent can kill this process group (including Stockfish) during any native
call. No partially advanced worker is reused after an interrupted request.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]


def emit(data):
    print(json.dumps(data, separators=(',', ':')), flush=True)


def configure(stockfish):
    for key in list(os.environ):
        if key.startswith(('FOW_', 'PYTHON_ENGINE_')):
            del os.environ[key]
    os.environ.update(FOW_REQUIRE_RUST='1', FOW_STOCKFISH=stockfish,
                      RAYON_NUM_THREADS='4', OPENBLAS_NUM_THREADS='1',
                      PYTHON_ENGINE_STOCKFISH_TIME_CAP_SECONDS='0.05',
                      PYTHON_ENGINE_STOCKFISH_SLACK_SECONDS='0.05')


def history_key(events):
    return hashlib.sha256(json.dumps(events, sort_keys=True,
                                    separators=(',', ':')).encode()).hexdigest()


class Worker:
    def __init__(self, role, side, seed):
        import chess
        from fow_chess.engine_profile import PROFILES
        from fow_chess.p_enum.enumerator import PEnumerator
        from benchmarks.misty_bridge.adapter import PrivateHistory
        PROFILES['v1.6'].apply_process_flags()
        self.role, self.side, self.seed = role, side, seed
        self.events, self.history, self.strategy = [], PrivateHistory(side), None
        self.valid = True
        if role == 'main':
            self.strategy = PROFILES['v1.6'].build_strategy(
                seed=seed, time_budget_seconds=5., p_max_size=16_000_000,
                capture_telemetry=True)
            self.strategy.reset(side)
            self.enum = self.strategy._engine.enumerator
        else:
            self.enum = PEnumerator(side, max_size=4096,
                                    rng=random.Random(seed ^ 0xA49F), use_rust_state=True)

    def state(self):
        return dict(size=self.enum.size, endpoint=len(self.events)-1,
                    historyKey=history_key(self.events), valid=self.valid)

    def advance(self, events):
        import chess
        if not self.valid:
            raise ValueError('Cannot advance an invalid belief')
        for event in events:
            if set(event) - {'kind', 'observation', 'ownMove'}:
                raise ValueError('Only private event fields are allowed')
            obs = self.history.accept(event['observation'])
            kind = event['kind']
            if self.history.ply == 0:
                if kind != 'initial':
                    raise ValueError('Initial observation required')
            else:
                expected = 'own' if (self.history.ply % 2 == 1) == self.side else 'opponent'
                if kind != expected:
                    raise ValueError('Private history phase mismatch')
                try:
                    target = self.strategy if self.strategy is not None else self.enum
                    if kind == 'own':
                        move = chess.Move.from_uci(event['ownMove'])
                        if self.strategy is not None:
                            target.observe_own_move(move, obs)
                        else:
                            target.update_own_move(move, obs)
                    elif self.strategy is not None:
                        target.observe_opp_move(obs)
                    else:
                        target.update_opp_move(obs)
                except RuntimeError:
                    if self.enum.size == 0:
                        self.valid = False
                        return dict(self.state(), depleted=True)
                    raise
            self.events.append(event)
        return self.state()

    def snapshot(self):
        if not self.valid or self.enum.size == 0:
            raise ValueError('Snapshot requires a complete bounded belief')
        # Dedicated RNG: exporting/reseeding cannot change main search sampling.
        fens = self.enum.sample_root_fens(n=4096, rng=random.Random(self.seed ^ len(self.events)))
        return dict(self.state(), fens=sorted(fens))

    def replace(self, snapshot, events):
        """Validate every board, then replace state at a complete current endpoint."""
        import chess
        import fow_rust
        from referee import FowBoard, fow_moves
        from fow_chess.visibility import visible_squares, piece_map_for_squares
        from fow_chess.engine_v2 import observation_event_fingerprint
        from fow_chess.p_enum.enumerator import PEnumerator
        from benchmarks.misty_bridge.adapter import PrivateHistory, decode
        if snapshot['endpoint'] != len(events)-1 or snapshot['historyKey'] != history_key(events):
            raise ValueError('Stale snapshot or mismatched private history')
        if not snapshot['valid'] or not 0 < len(snapshot['fens']) <= 4096:
            raise ValueError('Invalid recovery size')
        if len(set(snapshot['fens'])) != len(snapshot['fens']):
            raise ValueError('Duplicate recovery boards')
        h = PrivateHistory(self.side)
        fingerprints, last_own = [], None
        for event in events:
            obs = h.accept(event['observation'])
            if event['kind'] == 'initial':
                continue
            if event['kind'] == 'own':
                last_own = chess.Move.from_uci(event['ownMove'])
                fingerprints.append(observation_event_fingerprint('own', obs, move=last_own))
            else:
                fingerprints.append(observation_event_fingerprint('opp', obs))
        visible, pieces = decode(h.current)
        expected = {m.uci() for m in h.legal_moves()}
        if not expected:
            raise ValueError('No private legal actions at recovery endpoint')
        for fen in snapshot['fens']:
            b = FowBoard(fen)
            if b.turn != self.side or visible_squares(b, self.side) != visible:
                raise ValueError('Recovered board has wrong phase or visibility')
            if piece_map_for_squares(b, visible) != pieces:
                raise ValueError('Recovered board contradicts observation')
            if {m.uci() for m in fow_moves(b)} != expected:
                raise ValueError('Recovered board changes private legal actions')
        # Prepare a new native handle before touching the active enumerator.
        enum = PEnumerator(self.side, max_size=16_000_000 if self.role == 'main' else 4096,
                           rng=random.Random(self.seed ^ len(events)), use_rust_state=True)
        enum._pstate = fow_rust.PEnumState(snapshot['fens'])
        if enum._bottomk:
            enum._pstate.set_bottomk_cap(enum.max_size)
        if self.strategy is not None:
            rng_state = self.strategy._engine.rng.getstate()
            self.strategy.reset(self.side)  # clears all tree/carryover/policy state
            eng = self.strategy._engine
            eng.rng.setstate(rng_state)
            eng.enumerator = enum
            eng._observed_plies = len(events)-1
            eng.moves_chosen = sum(e['kind'] == 'own' for e in events)
            if last_own is not None:
                eng._prev_played_action_key = eng.rules.action_key(last_own)
            self.strategy._observation_history_events = fingerprints
        self.enum, self.history, self.events = enum, h, list(events)
        self.valid = True
        return dict(self.state(), recovered=True, approximate=True)

    def search(self, seconds, iterations=None):
        import chess
        from fow_chess.selfplay import PerspectiveView
        from benchmarks.misty_bridge.adapter import decode
        import fow_chess.engine_v2 as engine_v2
        if self.strategy is None or not self.valid:
            raise ValueError('Search requires a valid main worker')
        visible, pieces = decode(self.history.current)
        legal = self.history.legal_moves()
        view = PerspectiveView(self.side, legal, visible, pieces, None, 0)
        self.strategy._clock_time_enabled = False
        self.strategy.set_time_budget(seconds)
        if iterations is not None:
            self.strategy._iterations = iterations
        original = engine_v2.solve_multiroot_rust_tree
        def publish(*args, **kwargs):
            solution = original(*args, **kwargs)
            # Complete solver output only. No extra RNG draws or partial tree use.
            legal_set = set(legal)
            choices = [(p, m.uci()) for m, p in solution.strategy_at_root.items() if m in legal_set]
            if choices:
                emit(dict(progress=True, provisionalMove=max(choices)[1],
                          endpoint=len(self.events)-1, guarded=False))
            return solution
        engine_v2.solve_multiroot_rust_tree = publish
        try:
            chosen = self.strategy.pick_move(view)
        finally:
            engine_v2.solve_multiroot_rust_tree = original
        home = 0 if self.side else 56
        if (pieces.get(chosen.from_square) == chess.Piece(chess.KING, self.side)
                and chosen.from_square == home+4 and chosen.to_square in (home, home+7)):
            chosen = chess.Move(home+4, home+(2 if chosen.to_square == home else 6))
        if chosen not in legal:
            raise ValueError('Search produced an action outside the private legal set')
        solution = self.strategy._engine.last_solution
        return dict(self.state(), move=chosen.uci(), guarded=True,
                    roots=solution.n_roots if solution else 0,
                    iterations=solution.iterations if solution else 0,
                    policy={m.uci():p for m,p in solution.strategy_at_root.items()} if solution else {},
                    treeNodes=solution.total_tree_nodes if solution else 0)

    def dispatch(self, request):
        op = request['op']
        if op == 'advance': return self.advance(request['events'])
        if op == 'snapshot': return self.snapshot()
        if op == 'replace': return self.replace(request['snapshot'], request['events'])
        if op == 'search': return self.search(request['seconds'], request.get('iterations'))
        raise ValueError('Unknown worker operation')


def main():
    if sys.platform.startswith('linux'):
        # A vanished controller must not leave an enumerator running unattended.
        import ctypes
        import signal
        parent = os.getppid()
        if ctypes.CDLL(None).prctl(1, signal.SIGKILL) != 0:
            raise RuntimeError('Could not install parent-death signal')
        if os.getppid() != parent:
            raise SystemExit('Controller exited during worker startup')
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--role', choices=['main', 'backup'], required=True)
    p.add_argument('--side', choices=['white', 'black'], required=True)
    p.add_argument('--seed', type=int, required=True)
    p.add_argument('--stockfish', required=True)
    a = p.parse_args()
    configure(a.stockfish)
    w = Worker(a.role, a.side == 'white', a.seed)
    emit(dict(ready=True, **w.state()))
    try:
        for line in sys.stdin:
            started = time.monotonic()
            try:
                result = w.dispatch(json.loads(line))
                emit(dict(ok=True, result=result, workerSeconds=time.monotonic()-started))
            except Exception as error:
                emit(dict(ok=False, error=repr(error)))
                break  # partially processed state cannot serve another request
    finally:
        if w.strategy is not None:
            w.strategy.close()


if __name__ == '__main__':
    main()
