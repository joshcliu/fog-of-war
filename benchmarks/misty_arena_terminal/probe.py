"""Referee differential checks and private-input controller parity, in isolation."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]


def engine(seed, enabled):
    import fow_rust
    state = random.Random(seed).getstate()[1]
    e = fow_rust.EqEngine(list(state[:624]), state[624])
    e.set_private_castling(True)
    e.set_seed_once(True)
    if hasattr(e, 'set_arena_terminal'):
        e.set_arena_terminal(enabled)
    else:
        assert not enabled
    return e


def royal_oracle(board):
    # The official routine also handles draw counters. Isolate its royal-first
    # branch here: our feature deliberately does not claim repetition support.
    from referee import outcome
    b = board.copy(stack=False)
    b.halfmove_clock = 0
    result = outcome(b, Counter())
    if result is None or result[1] != 'King capturable':
        return None
    return 1. if result[0] == '1-0' else -1.


def positions(plan):
    from referee import FowBoard
    fens = [
        '4k3/8/8/8/8/8/4r3/4K2R w - - 0 1',  # current king may escape
        '4k3/8/8/8/8/8/4r3/4K2R b - - 0 1',  # previous king already lost
        'k4r2/8/8/8/8/8/8/4K2R w K - 0 1',   # castle through attack is allowed
        '4k3/8/8/8/3Pp3/8/4Q3/7K b - d3 0 9',  # fog-legal pinned EP
        '4k3/8/8/8/8/8/4K3/8 w - - 0 1',
        '7k/P7/8/8/8/8/8/4K3 w - - 0 1',
    ]
    boards = []
    for i, fen in enumerate(fens):
        b = FowBoard(fen)
        boards.extend([(f'synthetic-{i}-white', b), (f'synthetic-{i}-mirror', b.mirror())])
    selection = json.loads((ROOT/plan['selection']).read_text())
    for game in selection['games']:
        frames = json.loads((ROOT/plan['surveyRoot']/'replays'/(game['id']+'.json')).read_text())['frames']
        # Outcome-independent intermediate endpoints plus each game's last
        # nonterminal parent. Historical examples are diagnostic, never games.
        endpoints = {0, min(12, len(frames)-2), min(34, len(frames)-2), len(frames)-2}
        b = FowBoard()
        for i, frame in enumerate(frames):
            if i:
                b.push_uci(frame['move'])
            if i in endpoints:
                boards.append((f'{game["id"]}:{i}', b.copy(stack=False)))
    return boards


def native_checks(plan, enabled, seed):
    import chess
    from referee import FowBoard, fow_moves, observation
    from fow_chess.rules import ChessRules
    os.environ['FOW_EQ_ARENA_TERMINAL'] = '1' if enabled else '0'
    rules = ChessRules()
    rows = []; terminal_children = 0; current_king_threats = 0
    for index, (label, board) in enumerate(positions(plan)):
        for perspective in (True, False):
            e = engine(seed+index, enabled)
            root = e.add_root_from_fen(board.fen(en_passant='xfen'))
            expected = royal_oracle(board)
            assert rules.is_terminal(board) == (expected is not None) if enabled else True
            if enabled:
                assert e.node_is_terminal(root) == (expected is not None), label
                if expected is not None:
                    value = expected if perspective else -expected
                    assert e.root_node_values([root], perspective) == [value]
                    assert rules.terminal_value(board, perspective) == value
                    assert e.select_leaf(root, perspective) is None
                    assert e.expand_node(root, perspective) == []
                    rows.append(dict(id=label, perspective=perspective, rootTerminal=True, value=value))
                    continue
                if board.is_attacked_by(not board.turn, board.king(board.turn)):
                    current_king_threats += 1
            children = e.expand_node(root, perspective)
            encoded = {(c[0], c[1], c[2]) for c in children}
            def canonical(move):
                return (move.from_square, move.to_square, move.promotion or 0)
            assert encoded == {canonical(m) for m in fow_moves(board)}, label
            values = []; child_rows = []
            for f, t, p, child, terminal, value, wk, bk in children:
                after = FowBoard(e.node_fen(child))
                # Independently apply the canonicalized action in the referee.
                move = chess.Move(f, t, p or None)
                truth = board.copy(stack=False); truth.push(move)
                assert after.board_fen() == truth.board_fen() and after.turn == truth.turn, (label, move)
                for side in (True, False):
                    assert observation(after, side) == observation(truth, side), (label, move, side)
                expected_child = royal_oracle(truth)
                if enabled:
                    # Physically captured kings are unreachable from a legal
                    # arena state. Preserve their prior defensive interpretation.
                    if truth.king(truth.turn) is None and expected_child is None:
                        expected_child = -1. if truth.turn else 1.
                    assert terminal == (expected_child is not None), (label, move, truth.fen())
                    assert rules.is_terminal(truth) == terminal
                    if terminal:
                        terminal_children += 1
                        expected_value = expected_child if perspective else -expected_child
                        assert value == expected_value
                        assert rules.terminal_value(truth, perspective) == expected_value
                        assert e.expand_node(child, perspective) == []
                        assert e.select_leaf(child, perspective) is None
                values.append(value if terminal else .125)
                child_rows.append([f,t,p,terminal,value,e.node_fen(child),wk,bk])
            e.seed_expansion(root, values, perspective)
            for _ in range(8):
                e.equilibrium_pass_reach_weighted([root], perspective, [1.])
            if enabled:
                for child, expected_value in zip(children, values):
                    if child[4]:
                        assert e.root_node_values([child[3]], perspective) == [expected_value]
                try:
                    e.set_arena_terminal(False)
                except ValueError:
                    pass
                else:
                    raise AssertionError('Live tree semantics changed')
            keys, _ = e.node_children(root)
            rows.append(dict(id=label, perspective=perspective, children=child_rows,
                policy=e.current_strategy(e.node_infoset(root), keys),
                values=e.root_child_values([root], perspective)))
    digest = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
    if enabled:
        assert terminal_children >= 138 and current_king_threats >= 2
    return dict(passed=True, enabled=enabled, cases=len(rows), terminalChildren=terminal_children,
                currentKingThreatsRemainPlayable=current_king_threats, fingerprint=digest)


def turn(plan, enabled, seed, index, build, output):
    from benchmarks.misty_idle_budget import adapter as idle_adapter
    done = []
    def fixed_main():
        import chess
        from benchmarks.misty_resolve_throughout.configuration import configure
        configure(Path(plan['_stockfish']), enabled=True)
        assert os.environ['FOW_EQ_ARENA_TERMINAL'] == str(int(enabled))
        assert os.environ['FOW_EQ_SEED_ONCE'] == os.environ['FOW_EQ_CF_REACH'] == '1'
        from benchmarks.misty_idle_budget.policy import Controller, IdleBudgetEnumerator
        case = json.loads((ROOT/plan['cases'][index]).read_text())
        assert case['privateInputsOnly']
        side = case['color'] == 'white'
        c = Controller(side, seed)
        try:
            for ply, text in enumerate(case['observations']):
                if str(ply-1) in case['ownMoves']:
                    c.own = chess.Move.from_uci(case['ownMoves'][str(ply-1)])
                c.accept([text])
            assert c.enum.digest == case['originSnapshot']['digest']
            c.enum = IdleBudgetEnumerator(side, seed, initial_fens=case['roots'])
            c.strategy._engine.enumerator = c.enum
            c.enum.advance(time.monotonic()+1.)
            assert c.enum.native.finished() and c.enum.size == len(case['roots'])
            move, row = c.play([], 180., 2., fixed_iterations=512)
            assert row['source'] == 'search' and row['iterations'] == 512
            assert not row['error'] and not row['searchInterrupted'] and not row['guardIncomplete']
            assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
            assert row['arenaTerminal'] == enabled and move in c.history.legal_moves()
            assert row['decisionSeconds'] <= row['budgetSeconds']+.1
            sol = c.strategy._engine.last_solution
            fingerprint = {k:row[k] for k in ('move','roots','iterations','treeNodes','endpoint','digest','snapshot','commits')}
            fingerprint.update(policy={m.uci():v for m,v in sol.strategy_at_root.items()},
                rng=repr(c.strategy._engine.rng.getstate()), risk=row['kingGuard']['counts'], values=row['kingGuard']['values'])
            done.append(dict(passed=True, fingerprint=fingerprint, decision=row))
        finally:
            c.close()
    idle_adapter.main = fixed_main
    correctness = output.parent/'correctness.json'
    correctness.write_text(json.dumps(dict(arms=dict(combined=dict(build=str(build.relative_to(ROOT)), combined=True)))))
    from benchmarks.misty_arena_terminal import adapter
    sys.argv = [adapter.__file__, *(['--arena-terminal'] if enabled else []), '--seed-once',
        '--correctness-plan', str(correctness), '--correctness-arm', 'combined', *plan['baseFlags'],
        '--seed', str(seed), '--stockfish', plan['_stockfish']]
    adapter.main()
    assert len(done) == 1
    return done[0]


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--arm', choices=('parent','off','on'), required=True)
    p.add_argument('--kind', choices=('native','arithmetic','turn'), required=True)
    p.add_argument('--index', type=int, default=0)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args(); plan = json.loads(a.plan.read_text())
    build = ROOT/plan['build']/('parent' if a.arm=='parent' else 'candidate')
    sys.path[:0] = [str(build/'native'), str(build/'source/src')]
    manifest = json.loads((ROOT/plan['manifest']).read_text())
    plan['_stockfish'] = manifest['stockfish']
    if a.kind == 'native':
        result = native_checks(plan, a.arm=='on', plan['diagnosticSeed'])
    elif a.kind == 'arithmetic':
        from benchmarks.misty_counterfactual_repair.checks import native_oracle_checks
        from benchmarks.misty_seed_once.checks import run
        result = dict(passed=True, reach=native_oracle_checks(plan['diagnosticSeed']+1000),
                      seedOnce=run(plan['diagnosticSeed']+2000))
    else:
        result = turn(plan, a.arm=='on', plan['turnSeed']+a.index, a.index, build, a.output)
    import fow_rust.fow_rust as native
    assert Path(native.__file__).resolve().is_relative_to(build/'native')
    result.update(nativeSha256=hashlib.sha256(Path(native.__file__).read_bytes()).hexdigest(),
                  strengthEvidence=False)
    a.output.write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('fingerprint','decision','reach','seedOnce')}))


if __name__ == '__main__':
    main()
