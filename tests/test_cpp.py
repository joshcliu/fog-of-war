"""Native solver differential tests and observation-only protocol integration."""
import json
import math
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

import chess
from referee import FowBoard, fow_moves, observation
from uniform_random import ObservationTracker, candidates
from policy import VALUES, immediate
from reference.evaluator import Stockfish, terminal
from reference.search import Info, Node, cfr_pass, value
from test_reference import kuhn, best_response

ROOT = Path(__file__).resolve().parents[1]
BINARY = Path(os.environ.get('OBSCURO_BINARY', ROOT/'reference/assets/obscuro'))
ENGINE = ROOT/'reference/assets/stockfish14'


def probe(kind, text, timeout=30):
    result = subprocess.run([str(BINARY), '--engine', str(ENGINE), '--probe', kind], input=text,
                            capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        raise AssertionError(result.stderr)
    return [json.loads(line) for line in result.stdout.splitlines()]


def cfr_fixture(roots, infos, rounds):
    infos = list(infos)
    info_indices = {info: i for i, info in enumerate(infos)}
    nodes, rows, indices = [], [], {}
    def visit(node):
        if node in indices:
            return indices[node]
        children = [visit(c) for c in node.children or []]
        index = len(nodes)
        nodes.append(node); indices[node] = index
        rows.append(f'{info_indices[node.info] if node.info else -1} {node.value:.17g} '
                    f'{len(children)} ' + ' '.join(map(str, children)))
        return index
    root_rows = [f'{visit(node)} {p:.17g}' for node, p in roots]
    lines = [f'{len(infos)} {len(nodes)} {len(roots)} {rounds}']
    lines += [f'{int(info.player)} {len(info.actions)} ' +
              ' '.join(format(p, '.17g') for p in info.rm.strategy) for info in infos]
    return '\n'.join(lines + rows + root_rows) + '\n'


@unittest.skipUnless(BINARY.exists() and ENGINE.exists(), 'run make reference-setup')
class CppTests(unittest.TestCase):
    def test_native_structural_and_controller_checks(self):
        result = subprocess.run([str(ROOT/'reference/assets/obscuro-tests')], capture_output=True,
                                text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_threat_search_structural_checks(self):
        result = subprocess.run([str(ROOT/'reference/assets/threat-search-tests')],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_fog_value_structural_checks(self):
        result = subprocess.run([str(ROOT/'reference/assets/fog-evaluator-tests')],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_fog_blend_cli_preserves_terminal_values_and_zero_blend(self):
        names = ('sf_logit tempo material pawn_advance king_escapes king_ring_pressure '
                 'king_attacked stage_sf stage_tempo visibility enemy_king_seen '
                 'hidden_material hidden_majors hidden_king_ring_pressure').split()
        # The zero-logit model predicts a draw, making its blend with the raw
        # engine value independently calculable. Exact FoW terminals must win.
        boards = [FowBoard(), FowBoard('4k3/8/8/8/8/8/4Q3/4K3 w - - 0 1')]
        text = '\n'.join(b.fen(en_passant='fen', promoted=True) for b in boards)+'\n'
        raw = probe('evaluate', text)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'zero-model.txt'
            path.write_text('fog-value-v1 14\n'+'\n'.join(n+' 0' for n in names)+'\n')
            for blend in (0., .15):
                result = subprocess.run([str(BINARY), '--engine', str(ENGINE), '--probe', 'evaluate',
                                         '--fog-model', str(path), '--fog-blend', str(blend)],
                                        input=text, capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)
                got = [json.loads(line) for line in result.stdout.splitlines()]
                for board, baseline, changed in zip(boards, raw, got):
                    for move, value in baseline['values'].items():
                        child = board.copy(); child.push_uci(move)
                        expected = value if terminal(child) is not None else value*(1.-blend)
                        self.assertAlmostEqual(changed['values'][move], expected, delta=1e-12)
            for invalid in ('nan', '-0.1', '0.3'):
                result = subprocess.run([str(BINARY), '--fog-blend', invalid], input='',
                                        capture_output=True, text=True, timeout=10)
                self.assertNotEqual(result.returncode, 0)

    def test_counterfactual_passes_match_python_with_shared_information(self):
        roots, infos = kuhn()
        native = probe('cfr', cfr_fixture(roots, infos.values(), 50))[0]
        for _ in range(50):
            cfr_pass(roots, True, True)
            cfr_pass(roots, False, True)
        self.assertAlmostEqual(native['value'], sum(p*value(n) for n,p in roots), delta=1e-9)
        for expected, actual in zip(infos.values(), native['infos']):
            for name, values in [('strategy', expected.rm.strategy), ('q', expected.rm.q),
                                 ('cf', expected.cf_values), ('utilities', expected.utilities)]:
                for a, b in zip(values, actual[name]):
                    self.assertAlmostEqual(a, b, delta=1e-8)
            self.assertEqual(expected.rm.updates, actual['updates'])

    def test_native_kuhn_converges_against_exhaustive_best_response(self):
        roots, infos = kuhn()
        native = probe('cfr', cfr_fixture(roots, infos.values(), 6000))[0]
        for info, actual in zip(infos.values(), native['infos']):
            info.rm.strategy = actual['strategy']
        self.assertAlmostEqual(native['value'], -1/18, delta=.005)
        self.assertLess(best_response(roots, infos, True)-best_response(roots, infos, False), .015)

    def test_zero_reach_pruning_and_multiaction_passes_match_python(self):
        rng = random.Random(429)
        for seed in range(10):
            first = Info(('first',), True, list(range(3)))
            second = Info(('second',), False, list(range(4)))
            first.rm.strategy = [1., 0., 0.]
            second.rm.strategy = [0., .5, .5, 0.]
            roots = []
            for world in range(2):
                root = Node(None, (), info=first, children=[
                    Node(None, (), info=second, children=[
                        Node(None, (), rng.uniform(-2, 2), True) for _ in range(4)
                    ]) for _ in range(3)])
                roots.append((root, [0., .1, .9][world+bool(seed % 2)]))
            native = probe('cfr', cfr_fixture(roots, [first, second], 30))[0]
            for _ in range(30):
                cfr_pass(roots, True, True); cfr_pass(roots, False, True)
            for info, actual in zip([first, second], native['infos']):
                for a, b in zip(info.rm.strategy, actual['strategy']):
                    self.assertAlmostEqual(a, b, delta=1e-8)

    def test_fallback_actions_and_scores_match_on_private_histories(self):
        rng = random.Random(733); cases = []
        for _ in range(14):
            board = FowBoard()
            trackers = {side: ObservationTracker(side) for side in (False, True)}
            for ply in range(80):
                for side, tracker in trackers.items():
                    tracker.observe(observation(board, side))
                if terminal(board) is not None:
                    break
                tracker = trackers[board.turn]
                visible, moves = candidates(tracker.current, board.turn, tracker.rights, tracker.previous)
                expected = {}
                for move in moves:
                    after = visible.copy(); after.push(move)
                    king = after.king(board.turn)
                    score = immediate(visible, move, board.turn)
                    score -= 1000 * (king is None or after.is_attacked_by(not board.turn, king))
                    if after.is_attacked_by(not board.turn, move.to_square):
                        score -= VALUES[after.piece_type_at(move.to_square)] * (
                            .25 if after.is_attacked_by(board.turn, move.to_square) else .8)
                    enemy = after.king(not board.turn)
                    if enemy is not None and after.is_attacked_by(board.turn, enemy):
                        score += 1.2
                    expected[move.uci()] = score
                cases.append((f'{int(board.turn)} {tracker.rights} {tracker.previous or "-"} {tracker.current}', expected))
                # Mostly surviving moves to collect useful middlegame views.
                safe = []
                for move in fow_moves(board):
                    child = board.copy(); child.push(move)
                    if terminal(child) is None: safe.append(move)
                if not safe: break
                move = rng.choice(safe)
                trackers[board.turn].record_move(move); board.push(move)
        actual = probe('fallback', '\n'.join(row for row, _ in cases)+'\n')
        self.assertGreater(len(cases), 300)
        self.assertEqual(len(actual), len(cases))
        for (_, expected), got in zip(cases, actual):
            self.assertEqual(set(got), set(expected))
            for move, score in expected.items():
                self.assertAlmostEqual(got[move], score, delta=1e-10)

    def test_stockfish_depth_one_matches_python_including_fow_castles(self):
        boards = [FowBoard(),
                  FowBoard('k3r3/8/8/8/8/8/8/4K2R w K - 0 1'),
                  FowBoard('4k2r/8/8/8/8/8/8/K3R3 b k - 0 1'),
                  FowBoard('k7/6P1/8/8/8/8/8/4K3 w - - 0 1'),
                  FowBoard('k7/8/8/3pP3/8/8/8/4K3 w - d6 0 1')]
        rng = random.Random(12); board = FowBoard()
        for _ in range(25):
            safe = []
            for move in fow_moves(board):
                child = board.copy(); child.push(move)
                if terminal(child) is None: safe.append(child)
            if not safe: break
            board = rng.choice(safe); boards.append(board)
        native = probe('evaluate', '\n'.join(b.fen(en_passant='fen', promoted=True) for b in boards)+'\n')
        oracle = Stockfish()
        try:
            for board, actual in zip(boards, native):
                moves = sorted(fow_moves(board), key=lambda m: m.uci()); children = []
                for move in moves:
                    child = board.copy(); child.push(move); children.append(child)
                expected = oracle.children(board, moves, children)
                for move, score in zip(moves, expected):
                    self.assertAlmostEqual(score, actual['values'][move.uci()], delta=1e-12)
                self.assertEqual(actual['calls'], oracle.calls)
                self.assertEqual(actual['castles'], oracle.castle_fallbacks)
        finally:
            oracle.close()

    def test_protocol_both_modes_colors_and_parallel_workers(self):
        for mode in ('reference', 'research'):
            for side in (False, True):
                board = FowBoard()
                lines = ['fow', ('w' if side else 'b')+' 180 2', observation(board, side)]
                if not side:
                    board.push_uci('e2e4'); lines.append(observation(board, side))
                lines.append('180')
                # PATH cannot find Python; subprocess engine path is absolute.
                env = {**os.environ, 'PATH': '/nonexistent', 'PYTHONPATH': '/nonexistent'}
                result = subprocess.run([str(BINARY), '--engine', str(ENGINE), '--mode', mode, '--seconds', '.05',
                                         '--worlds', '16', '--diagnostics'], input='\n'.join(lines)+'\n',
                                        text=True, capture_output=True, timeout=10, env=env)
                self.assertEqual(result.returncode, 0, result.stderr)
                output = result.stdout.splitlines()
                self.assertEqual(output[0], 'ready')
                self.assertIn(chess.Move.from_uci(output[1].removeprefix('move ')), fow_moves(board))
                metrics = json.loads(result.stderr)
                self.assertEqual(metrics['implementation'], 'cpp')
                self.assertGreater(metrics['iterations'], 0)

    def test_hung_engine_is_killed_and_adaptive_returns_legal_fallback(self):
        with tempfile.TemporaryDirectory() as temp:
            fake = Path(temp)/'engine'
            fake.write_text(f'#!{sys.executable}\n'
                            'import sys,time\n'
                            'for line in sys.stdin:\n'
                            ' if line.strip()=="uci": print("id name Stockfish 14\\nuciok",flush=True)\n'
                            ' if line.strip()=="isready": print("readyok",flush=True)\n'
                            ' if line.startswith("go "): time.sleep(30)\n')
            fake.chmod(0o755)
            board = FowBoard()
            result = subprocess.run([str(BINARY), '--mode', 'research', '--engine', str(fake),
                                     '--serial', '--diagnostics'],
                                    input='fow\nw 2 .05\n'+observation(board, True)+'\n2\n',
                                    text=True, capture_output=True, timeout=3)
            self.assertEqual(result.returncode, 0, result.stderr)
            metrics = json.loads(result.stderr)
            self.assertTrue(metrics['fallback'])
            self.assertLess(metrics['decisionSeconds'], .25)
            move = chess.Move.from_uci(result.stdout.splitlines()[1][5:])
            self.assertIn(move, fow_moves(board))


if __name__ == '__main__':
    unittest.main()
