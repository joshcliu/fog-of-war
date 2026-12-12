"""Bounded controller diagnostics; injected depletion is never strength evidence."""
import argparse
from copy import deepcopy
import inspect
import json
from pathlib import Path
import random
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def portable_read(path, *args, **kwargs):
    return '0' if sys.platform == 'darwin' and str(path) == '/proc/self/statm' else ORIGINAL_READ(path, *args, **kwargs)


ORIGINAL_READ = Path.read_text


def structural():
    from benchmarks.misty_king_shield.controller import Controller as Parent
    from benchmarks.misty_hidden_captor.controller import Controller
    from benchmarks.misty_hidden_captor import adapter
    parent = inspect.getsource(Parent.play)
    expected = parent.replace('if not self.king_shield:', 'if not self.hidden_captor:', 1).replace(
        'shield.choose(', 'captor.choose(', 1)
    assert inspect.getsource(Controller.play) == expected
    c = object.__new__(Controller); c.hidden_captor = False
    with patch.object(Parent, 'play', return_value=('same', {})) as method:
        assert c.play([], 180., 2., 8) == ('same', {})
        method.assert_called_once_with([], 180., 2., 8)
    class Delegated(Exception): pass
    calls = []
    def execute(path, argv):
        calls.append((path, argv)); raise Delegated
    flags = ['--private-emergency', '--seed', '1752001']
    with patch.object(sys, 'argv', [adapter.__file__, *flags]), patch.object(adapter.os, 'execv', execute):
        try: adapter.main()
        except Delegated: pass
        else: raise AssertionError('Default-off adapter did not delegate')
    assert calls[0][1] == [sys.executable, str(ROOT/'benchmarks/misty_king_shield/adapter.py'), *flags]
    return dict(passed=True, bodyDelta='emergency selector only', defaultOffDelegation=True,
                strengthEvidence=False)


def normal(plan, arm, mode, seed, stockfish, out):
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(stockfish, enabled=True)
    import chess
    import fow_bounded as runtime
    from benchmarks.misty_king_shield.controller import Controller as Parent
    from benchmarks.misty_hidden_captor.controller import Controller
    case = json.loads((ROOT/plan['normalCase']).read_text())
    c = Parent(False, seed, king_shield=True) if arm == 'parent' else Controller(
        False, seed, king_shield=True, hidden_captor=arm == 'on')
    try:
        for event in case['events'][:4]:
            if event['kind'] == 'own': c.own = chess.Move.from_uci(event['ownMove'])
            c.accept([event['observation']])
        c.enum.advance(time.monotonic()+3.)
        assert c.enum.native.finished() and c.enum.size == 302
        endpoint, digest = len(c.enum.events), c.enum.digest
        original = runtime.checkpoint
        def checkpoint(solution):
            original(solution)
            if mode == 'deadline' and solution.iterations >= 64:
                runtime.CURRENT.search_deadline = time.monotonic()-.001
        remember = runtime.remember_move
        def remember_move(move, stage):
            remember(move, stage)
            if mode == 'commit-deadline' and runtime.CURRENT.completed_move is not None:
                runtime.CURRENT.deadline = time.monotonic()-.001
        with patch.object(runtime, 'checkpoint', checkpoint), patch.object(runtime, 'remember_move', remember_move), patch.object(Path, 'read_text', portable_read):
            move, row = c.play([], 180., 2., fixed_iterations=4096 if mode == 'deadline' else 8)
        save(out/'raw-decision.json', row)
        assert move in c.history.legal_moves()
        assert row['endpoint'] == endpoint and row['digest'] == digest
        assert row['decisionSeconds'] <= row['budgetSeconds']+.1
        assert row['source'] in ('search', 'search_checkpoint') and c.decision is not None
        if mode == 'deadline':
            assert row['searchInterrupted'] and row['iterations'] == 64
            assert row['retainedCommitStage'] is not None
        if mode == 'commit-deadline':
            assert row['source'] == 'search_checkpoint'
            assert row['retainedCommitUsed'] and row['retainedCommitStage'] is not None
            assert move.uci() == row['commits'][-1][1]
        else:
            assert 'counts' in row['kingGuard'] and 'values' in row['kingGuard']
        sol = c.strategy._engine.last_solution
        fingerprint = dict(move=move.uci(), roots=row['roots'], iterations=row['iterations'],
            treeNodes=row['treeNodes'], policy={m.uci(): v for m, v in sol.strategy_at_root.items()},
            rng=repr(c.strategy._engine.rng.getstate()), risk=row['kingGuard'].get('counts'),
            values=row['kingGuard'].get('values'))
        return dict(passed=True, arm=arm, decision=row, fingerprint=fingerprint,
                    faultInjection=mode if mode != 'normal' else None, strengthEvidence=False)
    finally: c.close()


def rollout(plan, index, arm, seed, stockfish, out):
    """Referee owns truth; controller gets only wire observations and own actions.

    Replace main support with an empty native ledger once at the anchor, then
    let the real controller consume every divergent observation and own action.
    This tests integration in a persistent emergency episode, not recovery rate.
    """
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(stockfish, enabled=True)
    import chess
    import fow_rust
    from referee import FowBoard, fow_moves, observation
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_resilience import emergency
    from benchmarks.misty_king_shield.controller import Controller as Parent
    from benchmarks.misty_hidden_captor.controller import Controller
    case = plan['rolloutCases'][index]; side = case['color'] == 'white'
    wire, own = private_fixture(ROOT/case['replay'], case['color'])
    c = Parent(side, seed, king_shield=True) if arm == 'parent' else Controller(side, seed, hidden_captor=True)
    rng = random.Random(seed); rows = []; frames = []; clock = 20.; increment = .2
    try:
        for ply in range(case['ply']+1):
            if ply and ply-1 in own: c.own = chess.Move.from_uci(own[ply-1])
            c.accept([wire[ply]])
        c.recent.extend([own[p] for p in sorted(own) if p < case['ply']][-12:])
        # Explicit engineering injection, isolated from live or frozen states.
        c.enum.native = fow_rust.BoundedBelief([], side, 262144, seed)
        for event in c.enum.events: c.enum.native.append(*event)
        c.enum.advance(time.monotonic()+1.)
        assert c.enum.native.finished() and c.enum.size == 0
        replay = json.loads((ROOT/case['replay']).read_text())
        board = FowBoard(); opponent = PrivateHistory(not side)
        for frame in replay['frames'][:case['ply']+1]:
            if frame['ply']: board.push_uci(frame['move'])
            opponent.accept(observation(board, not side))
        assert board.turn == side and observation(board, side) == c.history.current
        pending = []; reason = 'bounded continuation'; opponent_recent = []
        for step in range(plan['rolloutMaxPlies']):
            if board.king(True) is None or board.king(False) is None:
                reason = 'king captured'; break
            legal = list(fow_moves(board))
            if not legal: reason = 'no legal moves'; break
            if board.turn == side:
                with patch.object(Path, 'read_text', portable_read):
                    move, row = c.play(pending, clock, increment)
                pending.clear()
                assert set(legal) == set(c.history.legal_moves())
                assert move in legal and row['source'] == 'emergency'
                assert row['currentWorlds'] == 0 and row['selectedBelief'] == 'main'
                assert row['decisionSeconds'] <= row['budgetSeconds']+.1
                assert row['decisionSeconds'] < clock
                assert row['endpoint'] == c.history.ply and row['digest'] == c.enum.digest
                assert row['privateEmergency']['completed']
                if arm == 'on':
                    guard = row['privateEmergency']['hiddenCaptor']
                    assert guard['completed'] and guard['after'] == move.uci()
                    fact = guard['fact']
                    if fact is not None:
                        square = fact['square']
                        before_piece = chess.Piece.from_symbol(c.history.previous[square])
                        assert before_piece.color == side and before_piece.piece_type not in (chess.PAWN, chess.KING)
                        assert c.history.current[square] == '?'
                        # Referee audit only AFTER this decision was finalized.
                        actual = board.piece_at(square)
                        assert actual and actual.color != side and actual.piece_type in fact['types']
                clock = clock-row['decisionSeconds']+increment
                rows.append(dict(private=c.history.current, previousPrivate=c.history.previous, **row))
            else:
                private_legal = opponent.legal_moves()
                assert set(private_legal) == set(legal)
                move, report = emergency.choose(opponent, private_legal, opponent_recent, end=time.monotonic()+.02)
                assert report['completed']
                if report['scores']:
                    best = max(tuple(s['rank']) for s in report['scores'])
                    tied = [s['move'] for s in report['scores'] if tuple(s['rank']) == best]
                    move = chess.Move.from_uci(rng.choice(sorted(tied)))
                opponent_recent = (opponent_recent+[move.uci()])[-12:]
            board.push(move)
            frames.append(dict(ply=case['ply']+step+1, move=move.uci(), board=board.fen(),
                               white=observation(board, True), black=observation(board, False)))
            opponent.accept(observation(board, not side))
            pending.append(observation(board, side))
        assert rows
        result = dict(passed=True, case=case, arm=arm, decisions=rows, frames=frames,
            reason=reason, ownKingSurvived=board.king(side) is not None,
            enemyKingSurvived=board.king(not side) is not None,
            faultInjection='empty main support at anchor', strengthEvidence=False,
            opponent='private emergency heuristic with seeded equal-score ties',
            limitation='Historical anchors and artificial depletion; not a natural recovery or game-strength test')
        save(out/'continuation.json', result)
        return {k: v for k, v in result.items() if k not in ('decisions', 'frames')} | dict(
            decisions=len(rows), plies=len(frames), maximumSeconds=max(r['decisionSeconds'] for r in rows),
            captorUses=sum(r['privateEmergency'].get('hiddenCaptor', {}).get('applied', False) for r in rows))
    finally: c.close()


def wire_game(plan, color, seed, stockfish, out):
    from referee import run_match
    from benchmarks.misty_v1_opponents.match import audit_protocol
    from benchmarks.misty_idle_budget.match import audit_idle
    metrics = [out/'candidate.jsonl', out/'parent.jsonl']
    commands = [[sys.executable, str(ROOT/'benchmarks/misty_hidden_captor/adapter.py'),
                 *plan['wireFlags'], *(['--hidden-captor'] if i == 0 else []),
                 '--seed', str(seed+i*1000000), '--stockfish', stockfish,
                 '--metrics', str(metrics[i])] for i in range(2)]
    ordered = commands if color == 'white' else commands[::-1]
    save(out/'commands.json', ordered)
    replay = run_match(*ordered, base=20., increment=.2, max_plies=12)
    save(out/'replay.json', replay)
    assert replay['result'] != '*' and not replay.get('failedSide'), replay['reason']
    rows = [[json.loads(s) for s in path.read_text().splitlines()] for path in metrics]
    audit_rows = deepcopy(rows)
    for group in audit_rows:
        for row in group: row['virtualBytes'] = 0
    sides = [color, 'black' if color == 'white' else 'white']
    startup = audit_protocol(replay, dict(zip(sides, audit_rows)),
                             {side: 'bounded-misty' for side in sides}, dict(base=20., increment=.2))
    for group in rows:
        for row in group:
            audit_idle(row)
            assert row['decisionSeconds'] <= row['budgetSeconds']+.1
            assert row['selectedBelief'] == 'main' and row['shadowBelief'] is None
    assert all(r['privateEmergency']['hiddenCaptor']['enabled'] for r in rows[0])
    assert all('hiddenCaptor' not in r['privateEmergency'] for r in rows[1])
    return dict(passed=True, color=color, seed=seed, decisions=sum(map(len, rows)),
                startup=startup, reason=replay['reason'], strengthEvidence=False,
                virtualMemoryValidated=False, rawMetricsPreserved=True)


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', required=True, type=Path)
    p.add_argument('--mode', choices=('structural', 'normal', 'deadline', 'commit-deadline', 'rollout', 'wire'))
    p.add_argument('--color')
    p.add_argument('--arm'); p.add_argument('--index', type=int); p.add_argument('--seed', type=int)
    p.add_argument('--stockfish'); p.add_argument('--output', type=Path)
    a = p.parse_args(); plan = json.loads(a.plan.read_text())
    if a.mode:
        if a.mode == 'structural': result = structural()
        elif a.mode in ('normal', 'deadline', 'commit-deadline'): result = normal(plan, a.arm, a.mode, a.seed, a.stockfish, a.output)
        elif a.mode == 'wire': result = wire_game(plan, a.color, a.seed, a.stockfish, a.output)
        else: result = rollout(plan, a.index, a.arm, a.seed, a.stockfish, a.output)
        print(json.dumps(result), flush=True); return
    with locked_job(a.plan) as job:
        assert json.loads((ROOT/plan['prerequisite']).read_text())['passed']
        assert sha(job.runtime['stockfish']) == job.runtime['stockfishSha256']
        results = {}
        for attempt in plan['attempts']:
            command = [job.runtime['pythonPath'], __file__, '--plan', a.plan.resolve(), *attempt['args'],
                       '--stockfish', job.runtime['stockfish'], '--output', job.out/attempt['id']]
            folder = job.run(attempt['id'], command, attempt['timeoutSeconds'])
            result = json.loads((folder/'stdout.txt').read_text().splitlines()[-1]); assert result['passed']
            results[attempt['id']] = result
        assert results['parent']['fingerprint'] == results['off']['fingerprint'] == results['on']['fingerprint']
        summary = {k: {f: v for f, v in r.items() if f not in ('decision', 'fingerprint')} for k, r in results.items()}
        gate = dict(passed=True, defaultOffParity=True, healthySearchParity=True,
                    completedSearchRetained=True, results=summary, strengthEvidence=False,
                    linuxValidated=False, protocolSha256=sha(a.plan))
        save(job.out/'gate.json', gate)


if __name__ == '__main__': main()
