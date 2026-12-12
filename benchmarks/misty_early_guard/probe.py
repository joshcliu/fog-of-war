"""Early-scan contracts, native fixed-work parity and private live simulations."""
import argparse
from contextlib import nullcontext
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import random
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_hidden_captor.integration import portable_read
from benchmarks.misty_early_guard.runtime import early_guard


def contracts():
    import chess
    import fow_bounded as runtime
    from benchmarks.misty_deadline_contract.adapter import Snapshot
    from referee import FowBoard, fow_moves
    runtime.ENABLE_KING_GUARD = True
    board = FowBoard('4k3/8/8/8/8/8/r7/4K3 w - - 0 1')
    legal = tuple(fow_moves(board))

    class Enum:
        size = 1
        snapshot = Snapshot(2, 'fixture', 1, 1, 'exact')
        def validate(self, snapshot):
            if snapshot != self.snapshot: raise ValueError('stale snapshot')
        def sample_root_fens(self, *, n, rng):
            assert n == 1
            return [board.fen()]

    engine = SimpleNamespace(enumerator=Enum(), perspective=True, rng=random.Random(7))
    values = {m: .9 if m.uci() == 'e1d2' else .8 for m in legal}
    original = runtime.prepare_king_guard

    class Strategy:
        _engine = engine
        last_policy_action = None
        def set_time_budget(self, seconds): self.budget = seconds
        def pick_move(self, view):
            assert runtime.CURRENT.king_guard['values'] == {}
            runtime.CURRENT.phase = 'commit'
            # Deliberately expire the deadline after precomputation. A table
            # already complete for this snapshot must not require a new scan.
            runtime.CURRENT.deadline = time.monotonic()-.01
            runtime.prepare_king_guard(engine, values)
            return chess.Move.from_uci('e1d2')

    def turn():
        t = runtime.Turn(time.monotonic()+5., time.monotonic()+4., 2, 'fixture')
        t.legal_moves, t.enumerator, t.private_king = legal, engine.enumerator, chess.E1
        return t

    with turn() as t:
        original(engine, values)
        expected = deepcopy(t.king_guard)
        assert expected['completed']
    strategy = Strategy(); before = engine.rng.getstate()
    with early_guard(runtime, strategy, enabled=False):
        assert runtime.prepare_king_guard is original and 'pick_move' not in vars(strategy)
    with early_guard(runtime, strategy, enabled=True):
        with turn() as t:
            chosen = strategy.pick_move(None)
            assert t.king_guard['counts'] == expected['counts']
            assert t.king_guard['values'] == expected['values']
            assert t.king_guard['computedBeforeSearch'] and 0 < strategy.budget <= 4.
            result = runtime.finish_king_guard(chosen)
            assert result in legal
            # Every cache identity component is independently checked.
            old = engine.enumerator.snapshot
            engine.enumerator.snapshot = replace(old, generation=2)
            try: runtime.prepare_king_guard(engine, values)
            except ValueError: pass
            else: raise AssertionError('Stale snapshot accepted')
            engine.enumerator.snapshot = old
            for attr, bad in [('digest', 'wrong'), ('endpoint', 3), ('legal_moves', legal[:-1])]:
                saved = getattr(t, attr); setattr(t, attr, bad)
                try: runtime.prepare_king_guard(engine, values)
                except AssertionError: pass
                else: raise AssertionError('Changed '+attr+' accepted')
                setattr(t, attr, saved)
    assert 'pick_move' not in vars(strategy) and runtime.prepare_king_guard is original
    assert engine.rng.getstate() == before
    try:
        with early_guard(runtime, strategy, enabled=True): raise RuntimeError('injected')
    except RuntimeError: pass
    assert 'pick_move' not in vars(strategy) and runtime.prepare_king_guard is original
    # An incomplete native scan must never be cached as a complete table.
    class Failed(Strategy):
        def pick_move(self, view):
            assert not getattr(runtime.CURRENT, 'early_king_table', None)
            assert not runtime.CURRENT.king_guard['completed']
            return legal[0]
    import fow_rust
    with patch.object(fow_rust, 'king_risk_counts', return_value=None):
        with early_guard(runtime, Failed(), enabled=True):
            # Use a stable strategy object so the installed method is invoked.
            pass
        s = Failed()
        with early_guard(runtime, s, enabled=True), turn(): s.pick_move(None)
    class Book(Strategy):
        def pick_move(self, view): self.last_policy_action = 'fixture:pre'; return legal[0]
    s = Book()
    with early_guard(runtime, s, enabled=True), turn() as t:
        s.pick_move(None)
        assert t.king_guard is None and t.early_king_table is None
    return dict(passed=True, nativeCountParity=True, lateDeadlineReuse=True,
                staleSnapshotRejected=True, placeholderValuesCleared=True,
                incompleteScanNotCached=True, bookContract=True, hooksRestored=True,
                defaultOffDelegation=True, engineRngUnchanged=True, strengthEvidence=False)


def normal(plan, arm, mode, seed, stockfish, out):
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(stockfish, enabled=True)
    import chess
    import fow_bounded as runtime
    from benchmarks.misty_idle_budget.policy import Controller as Parent
    from benchmarks.misty_early_guard.controller import Controller
    case = json.loads((ROOT/plan['normalCase']).read_text())
    c = Parent(False, seed) if arm == 'parent' else Controller(False, seed, early_king_guard=arm == 'on')
    try:
        for event in case['events'][:4]:
            if event['kind'] == 'own': c.own = chess.Move.from_uci(event['ownMove'])
            c.accept([event['observation']])
        c.enum.advance(time.monotonic()+3.)
        assert c.enum.native.finished() and c.enum.size == 302
        snapshot = c.enum.snapshot
        checkpoint, remember = runtime.checkpoint, runtime.remember_move
        def interrupt_search(solution):
            checkpoint(solution)
            if mode == 'deadline' and solution.iterations >= 64:
                runtime.CURRENT.search_deadline = time.monotonic()-.001
        def interrupt_commit(move, stage):
            remember(move, stage)
            if mode == 'commit-deadline' and runtime.CURRENT.completed_move is not None:
                runtime.CURRENT.deadline = time.monotonic()-.001
        with patch.object(runtime, 'checkpoint', interrupt_search), patch.object(runtime, 'remember_move', interrupt_commit), patch.object(Path, 'read_text', portable_read):
            move, row = c.play([], 180., 2., fixed_iterations=4096 if mode == 'deadline' else 8)
        save(out/'raw-decision.json', row)
        assert row['endpoint'] == snapshot.endpoint and row['digest'] == snapshot.digest
        assert move in c.history.legal_moves() and c.decision is not None
        assert row['source'] in ('search', 'search_checkpoint')
        assert row['decisionSeconds'] <= row['budgetSeconds']+.1
        assert row['kingGuard']['completed'] and row['kingGuard']['output'] == move.uci()
        if arm == 'on': assert row['kingGuard']['computedBeforeSearch']
        if mode == 'deadline': assert row['searchInterrupted'] and row['iterations'] == 64
        if mode == 'commit-deadline': assert row['retainedCommitUsed']
        sol = c.strategy._engine.last_solution
        fingerprint = dict(move=move.uci(), roots=row['roots'], iterations=row['iterations'],
            treeNodes=row['treeNodes'], policy={m.uci(): v for m,v in sol.strategy_at_root.items()},
            rng=repr(c.strategy._engine.rng.getstate()), risk=row['kingGuard']['counts'],
            values=row['kingGuard']['values'])
        return dict(passed=True, fingerprint=fingerprint, decision=row, faultInjection=mode,
                    strengthEvidence=False)
    finally: c.close()


def live(plan, seed, color, stockfish, out):
    """Both bots receive private observations; referee truth only checks legality."""
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(stockfish, enabled=True)
    import chess
    from referee import FowBoard, fow_moves, observation
    from benchmarks.misty_idle_budget.policy import Controller as Parent
    from benchmarks.misty_early_guard.controller import Controller
    from benchmarks.misty_soft_selection.guard_contract import audit_row
    side = color == 'white'
    bots = {}; rows = []; frames = []; board = FowBoard(); clocks = {True: 20., False: 20.}
    pending = {s: [observation(board, s)] for s in clocks}
    try:
        bots[side] = Controller(side, seed, early_king_guard=True)
        bots[not side] = Parent(not side, seed+1000000)
        for ply in range(plan['liveMaxPlies']):
            if board.king(True) is None or board.king(False) is None: break
            active = board.turn; c = bots[active]
            with patch.object(Path, 'read_text', portable_read):
                move, row = c.play(pending[active], clocks[active], .2)
            pending[active].clear()
            row['candidate'] = active == side
            rows.append(row); save(out/'decisions.json', rows)
            assert move in fow_moves(board) and set(c.history.legal_moves()) == set(fow_moves(board))
            assert row['decisionSeconds'] <= row['budgetSeconds']+.1 and row['decisionSeconds'] < clocks[active]
            assert row['endpoint'] == c.history.ply and row['digest'] == c.enum.digest
            if row['source'] != 'book': audit_row(row)
            if active == side and row['source'] in ('search','search_checkpoint'):
                assert row['kingGuard']['computedBeforeSearch']
            clocks[active] += .2-row['decisionSeconds']
            board.push(move)
            frames.append(dict(ply=ply+1, move=move.uci(), white=observation(board,True), black=observation(board,False), board=board.fen()))
            save(out/'frames.json', frames)
            for s in pending: pending[s].append(observation(board,s))
        return dict(passed=True, seed=seed, color=color, plies=len(rows),
                    candidateSearchDecisions=sum(r['candidate'] and r['source'].startswith('search') for r in rows),
                    emergencyDecisions=sum(r['source']=='emergency' for r in rows),
                    minimumClock=min(clocks.values()), strengthEvidence=False,
                    limitation='Direct-controller short-clock simulation, not wire or strength validation')
    finally:
        for c in bots.values(): c.close()


def main():
    p=argparse.ArgumentParser(); p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--mode'); p.add_argument('--arm'); p.add_argument('--seed',type=int)
    p.add_argument('--color'); p.add_argument('--stockfish'); p.add_argument('--output',type=Path)
    a=p.parse_args(); plan=json.loads(a.plan.read_text())
    if a.mode:
        if a.mode=='contracts': result=contracts()
        elif a.mode=='live': result=live(plan,a.seed,a.color,a.stockfish,a.output)
        else: result=normal(plan,a.arm,a.mode,a.seed,a.stockfish,a.output)
        print(json.dumps(result),flush=True); return
    with locked_job(a.plan) as job:
        assert sha(job.runtime['stockfish']) == job.runtime['stockfishSha256']
        results={}
        for attempt in plan['attempts']:
            folder=job.run(attempt['id'],[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),
                *attempt['args'],'--stockfish',job.runtime['stockfish'],'--output',job.out/attempt['id']],
                attempt['timeoutSeconds'])
            result=json.loads((folder/'stdout.txt').read_text().splitlines()[-1]); assert result['passed']
            results[attempt['id']]=result
            if attempt['id']=='on':
                assert results['parent']['fingerprint']==results['off']['fingerprint']==result['fingerprint']
        save(job.out/'gate.json',dict(passed=True,processes=len(results),strengthEvidence=False,
            linuxValidated=False,results={k:{f:v for f,v in r.items() if f not in ('decision','fingerprint')} for k,r in results.items()}))


if __name__=='__main__': main()
