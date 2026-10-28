"""Run only on Sketch5 under its parent compute/source locks."""
from collections import Counter
import copy
import random
import unittest
import chess
import numpy as np
import torch
from research.attacker.policy import PrivateMemory, Policy, batch, decide
from research.attacker.data import replay_rows
from research.attacker.train import advantages
from referee import FowBoard, fow_moves, observation, position_key, outcome, make_frame


class PrivatePolicyTests(unittest.TestCase):
    def test_private_legal_actions_across_games(self):
        rng = random.Random(7980026)
        for _ in range(20):
            board = FowBoard(); memories = {side: PrivateMemory(side) for side in (True, False)}
            repetitions = Counter({position_key(board): 1})
            for _ in range(100):
                if outcome(board, repetitions): break
                for side in memories: memories[side].observe(observation(board, side))
                moves, _ = memories[board.turn].actions()
                self.assertEqual(set(moves), set(fow_moves(board)))
                move = rng.choice(moves); memories[board.turn].record_move(move)
                board.push(move); repetitions[position_key(board)] += 1

    def test_no_truth_future_or_opponent_move_inputs(self):
        board = FowBoard(); replay = {'frames': [make_frame(board, [180,180])], 'result': '1-0'}
        for uci in ['e2e4','e7e5','g1f3','b8c6','f1c4','g8f6']:
            board.push_uci(uci); replay['frames'].append(make_frame(board,[180,180],uci))
        original = replay_rows(replay, True)
        altered = copy.deepcopy(replay); altered['result'] = '0-1'
        for i, frame in enumerate(altered['frames']):
            frame['board'] = 'hidden truth forbidden'; frame['black'] = 'opponent private forbidden'
            frame['clocks'] = [-999,-999]
            if i % 2 == 0: frame['move'] = 'unavailable opponent move'
        changed = replay_rows(altered, True)
        for before, after in zip(original, changed):
            np.testing.assert_array_equal(before['features'], after['features'])
            np.testing.assert_array_equal(before['actions'], after['actions'])
            self.assertEqual(before['selected'], after['selected'])
        prefix = replay_rows({'frames': replay['frames'][:4]}, True)
        for before, after in zip(original, prefix):
            np.testing.assert_array_equal(before['features'], after['features'])

    def test_color_canonicalization(self):
        board = FowBoard(); white = PrivateMemory(True); black = PrivateMemory(False)
        white.observe(observation(board, True)); black.observe(observation(board, False))
        np.testing.assert_array_equal(white.features(), black.features())
        self.assertEqual({tuple(a) for a in white.actions()[1]}, {tuple(a) for a in black.actions()[1]})

    def test_explicit_castling_and_promotion(self):
        for fen in ['r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1',
                    '7k/P7/8/8/8/8/8/7K w - - 0 1']:
            board = FowBoard(fen); memory = PrivateMemory(board.turn)
            memory.observe(observation(board, board.turn))
            self.assertEqual(set(memory.actions()[0]), set(fow_moves(board)))

    def test_en_passant_private_history(self):
        board = FowBoard(); memory = PrivateMemory(True)
        for uci in ['e2e4','a7a6','e4e5','d7d5']:
            memory.observe(observation(board, True))
            if board.turn: memory.record_move(chess.Move.from_uci(uci))
            board.push_uci(uci)
        memory.observe(observation(board, True))
        self.assertIn(chess.Move.from_uci('e5d6'), memory.actions()[0])
        self.assertEqual(set(memory.actions()[0]), set(fow_moves(board)))

    def test_gradient_mask_and_sampling(self):
        torch.set_num_threads(1); torch.manual_seed(26)
        model = Policy(); memory = PrivateMemory(True); board = FowBoard()
        memory.observe(observation(board, True)); moves, actions = memory.actions()
        rows = [{'features': memory.features(), 'actions': actions},
                {'features': memory.features(), 'actions': actions[:1]}]
        logits, values = model(*batch(rows, 'cpu'))
        self.assertTrue(torch.isfinite(values).all())
        self.assertTrue((logits.softmax(-1)[1,1:] == 0).all())
        old = model.actor[-1].weight.detach().clone()
        optim = torch.optim.Adam(model.parameters(), lr=.001)
        loss = -logits.log_softmax(-1)[0,0]+values.square().mean()
        loss.backward(); optim.step()
        self.assertFalse(torch.equal(old, model.actor[-1].weight))
        move, row = decide(model, memory, np.random.default_rng(1))
        self.assertIn(move, moves)
        current, _ = model(*batch([row], 'cpu'))
        self.assertAlmostEqual(row['logprob'], float(current.log_softmax(-1)[0,row['selected']]), places=5)

    def test_terminal_credit_has_correct_sign(self):
        for reward in (-1, 1):
            rows = [{'value': 0.} for _ in range(4)]
            advantages(rows, reward)
            self.assertTrue(all(r['advantage']*reward > 0 for r in rows))
            self.assertEqual(rows[-1]['return'], reward)


if __name__ == '__main__': unittest.main()
