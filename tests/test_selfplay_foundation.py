"""Private-interface and recurrent-learning contracts, before any training."""
from collections import Counter
import random
import unittest

import chess
import numpy as np
import torch

from research.selfplay.collect import Collector
from research.selfplay.environment import Environment
from research.selfplay.model import Policy
from research.selfplay.optimization import ppo_loss
from research.selfplay.private import PrivateStream, pad_actions
from research.selfplay.returns import advantages
from referee import FowBoard, fow_moves, observation, outcome, position_key


class PrivateContracts(unittest.TestCase):
    def test_hidden_truth_is_not_an_input(self):
        a, b = FowBoard(), FowBoard()
        b.remove_piece_at(chess.B8)
        b.set_piece_at(chess.A6, chess.Piece(chess.KNIGHT, chess.BLACK))
        self.assertNotEqual(a.board_fen(), b.board_fen())
        self.assertEqual(observation(a, True), observation(b, True))
        x = PrivateStream(True).observe(observation(a, True))
        y = PrivateStream(True).observe(observation(b, True))
        np.testing.assert_array_equal(x.features, y.features)
        self.assertEqual(x.moves, y.moves)
        np.testing.assert_array_equal(x.actions, y.actions)

    def test_stream_phase_and_own_action_only(self):
        env = Environment()
        self.assertTrue(env.events[True].own_turn)
        self.assertFalse(env.events[False].own_turn)
        env.step("e2e4")
        white, black = env.events[True], env.events[False]
        self.assertFalse(white.own_turn)
        self.assertTrue(black.own_turn)
        self.assertEqual(white.features[13].sum(), 1)
        self.assertEqual(white.features[14].sum(), 1)
        self.assertEqual(black.features[13:19].sum(), 0)  # No opponent action token.
        env.step("e7e5")
        self.assertEqual(env.events[True].features[13:19].sum(), 0)
        self.assertEqual(env.events[False].features[13].sum(), 1)

    def test_missing_duplicate_and_illegal_action_fail_closed(self):
        s = PrivateStream(True)
        view = observation(FowBoard(), True)
        s.observe(view)
        with self.assertRaises(ValueError): s.observe(view)
        with self.assertRaises(ValueError): s.record_move("a1a8")
        s.record_move("e2e4")
        with self.assertRaises(ValueError): s.record_move("d2d4")
        with self.assertRaises(ValueError): PrivateStream(False).record_move("e7e5")

    def test_fog_castle_promotion_and_en_passant(self):
        # Castling through an attacked f1 is legal in Fog of War.
        board = FowBoard("k4r2/8/8/8/8/8/8/4K2R w K - 0 1")
        event = PrivateStream(True).observe(observation(board, True))
        self.assertTrue(board.is_attacked_by(False, chess.F1))
        self.assertIn("e1g1", event.moves)
        self.assertEqual(set(event.moves), {m.uci() for m in fow_moves(board)})
        board = FowBoard("7k/P7/8/8/8/8/8/7K w - - 0 1")
        event = PrivateStream(True).observe(observation(board, True))
        self.assertEqual({m for m in event.moves if m.startswith("a7a8")},
                         {"a7a8" + p for p in "qrbn"})
        # Orthodox pinned-pawn EP is still a valid FOW move.
        board = FowBoard("k3r3/3p4/8/4P3/8/8/8/4K3 b - - 0 1")
        stream = PrivateStream(True)
        stream.count = 1  # Fixture begins immediately before an opponent move.
        stream.observe(observation(board, True))
        board.push(chess.Move.from_uci("d7d5"))
        event = stream.observe(observation(board, True))
        self.assertIn("e5d6", event.moves)
        self.assertEqual(set(event.moves), {m.uci() for m in fow_moves(board)})

    def test_random_trajectories_match_referee_and_preserve_every_event(self):
        rng = random.Random(74910001)
        for _ in range(24):
            env, oracle = Environment(), FowBoard()
            reps = Counter({position_key(oracle): 1})
            streams = {True: PrivateStream(True), False: PrivateStream(False)}
            for ply in range(320):
                self.assertEqual(env.terminal, outcome(oracle, reps))
                if env.terminal is not None:
                    break
                for side in (True, False):
                    event = streams[side].observe(observation(oracle, side))
                    np.testing.assert_array_equal(event.features, env.events[side].features)
                    self.assertEqual(event.moves, env.events[side].moves)
                self.assertEqual(set(env.events[oracle.turn].moves), {m.uci() for m in fow_moves(oracle)})
                uci = rng.choice(sorted(m.uci() for m in fow_moves(oracle)))
                side = oracle.turn
                streams[side].record_move(uci)
                oracle.push(chess.Move.from_uci(uci))
                reps[position_key(oracle)] += 1
                events, rewards = env.step(uci)
                self.assertEqual(env.audit()["fen"], oracle.fen(en_passant="fen"))
                self.assertEqual(rewards[True], -rewards[False])
                if env.terminal is not None:
                    self.assertIsNone(events)
                else:
                    self.assertEqual(rewards, {True: 0., False: 0.})
            # Reaching this artificial test boundary is not assigned a draw.
            if env.terminal is None:
                self.assertIsNotNone(env.events)

    def test_repetition_and_terminal_sign(self):
        env = Environment()
        for move in ["g1f3", "g8f6", "f3g1", "f6g8"] * 2:
            events, rewards = env.step(move)
        self.assertEqual(env.terminal, ("1/2-1/2", "Threefold repetition"))
        self.assertEqual(rewards, {True: 0., False: 0.})
        with self.assertRaises(ValueError): env.step("a2a3")
        env = Environment()
        for move in ["f2f3", "e7e5", "g2g4", "d8h4", "a2a3"]:
            _, rewards = env.step(move)
        self.assertEqual(env.terminal, ("0-1", "King capturable"))
        self.assertEqual(rewards, {True: -1., False: 1.})
        board = FowBoard("7k/8/8/8/8/8/8/K7 w - - 100 51")
        self.assertEqual(outcome(board, Counter({position_key(board): 1})),
                         ("1/2-1/2", "50-move rule"))


class RecurrentContracts(unittest.TestCase):
    def setUp(self):
        torch.set_num_threads(1)
        torch.manual_seed(74910101)
        self.model = Policy().eval()

    def test_replay_equals_streaming_and_both_player_states_are_separate(self):
        env = Environment()
        history = [np.stack([env.events[s].features for s in (True, False)])]
        for move in ["e2e4", "e7e5", "g1f3", "b8c6"]:
            env.step(move)
            history.append(np.stack([env.events[s].features for s in (True, False)]))
        features = torch.from_numpy(np.stack(history))
        with torch.no_grad():
            states, _ = self.model.sequence(features)
            hidden = self.model.initial_state(2)
            for t, event in enumerate(features):
                hidden, _ = self.model.observe(event, hidden)
                torch.testing.assert_close(hidden, states[t], rtol=0, atol=0)
            for side in (0, 1):
                alone, _ = self.model.sequence(features[:, side:side+1])
                torch.testing.assert_close(alone[:, 0], states[:, side], atol=1e-6, rtol=1e-5)
        self.assertFalse(torch.equal(states[-1, 0], states[-1, 1]))

    def test_action_padding_has_zero_mass_and_bad_mask_fails(self):
        a = Environment().events[True]
        env = Environment()
        for move in ["e2e4", "e7e5"]: env.step(move)
        b = env.events[True]
        actions, mask = pad_actions([a, b])
        hidden, spatial = self.model.observe(torch.from_numpy(np.stack([a.features, b.features])),
                                              self.model.initial_state(2))
        logits, value = self.model.decision(hidden, spatial, torch.from_numpy(actions), torch.from_numpy(mask))
        self.assertTrue(torch.isfinite(value).all())
        self.assertEqual(float(logits.softmax(-1)[~torch.from_numpy(mask)].sum().detach()), 0.)
        with self.assertRaises(ValueError):
            self.model.decision(hidden, spatial, torch.from_numpy(actions), torch.zeros_like(torch.from_numpy(mask)))

    def test_chunk_boundary_does_not_reset_or_invent_draw(self):
        a = Collector(self.model, 4, 74910201)
        b = Collector(self.model, 4, 74910201)
        ar, ag = a.chunk(32)
        br, bg = b.chunk(7)
        cr, cg = b.chunk(25)
        self.assertEqual(ar, br + cr)
        self.assertEqual(ag, bg + cg)
        self.assertEqual([e.audit() for e in a.envs], [e.audit() for e in b.envs])
        torch.testing.assert_close(a.hidden, b.hidden, atol=0, rtol=0)
        for i, env in enumerate(a.envs):
            if not env.moves: self.assertEqual(float(a.hidden[2*i:2*i+2].abs().sum()), 0.)

    def test_memory_can_address_visually_identical_destinations(self):
        # Equal spatial features must not force equal action representations.
        # Both canonical origin and destination coordinates are trainable inputs.
        hidden=self.model.initial_state(1)
        spatial=torch.zeros(1,64,32)
        actions=torch.tensor([[[12,28,0],[12,36,0]]])
        logits,_=self.model.decision(hidden,spatial,actions,torch.ones(1,2,dtype=torch.bool))
        self.assertNotEqual(float(logits[0,0].detach()),float(logits[0,1].detach()))
        logits[0,0].backward()
        self.assertGreater(float(self.model.square.weight.grad[12].abs().sum()),0.)
        self.assertGreater(float(self.model.square.weight.grad[28].abs().sum()),0.)


class ReturnContracts(unittest.TestCase):
    def test_full_game_returns_keep_same_player_sign(self):
        for reward in (-1., 0., 1.):
            a, ret = advantages([0., 0., reward], [.2, .1, -.3], [False, False, True], 99., lam=1.)
            np.testing.assert_allclose(ret, reward, atol=1e-7)
            np.testing.assert_allclose(a, reward - np.array([.2, .1, -.3]), atol=1e-7)

    def test_cutoff_bootstraps_not_draw(self):
        _, ret = advantages([0., 0.], [.2, .3], [False, False], .7, lam=1.)
        np.testing.assert_allclose(ret, [.7, .7])
        _, terminal = advantages([0.], [.2], [True], .7, lam=1.)
        np.testing.assert_allclose(terminal, [0.])

    def test_episode_boundary_and_finite_contract(self):
        _, ret = advantages([1., -1.], [0., 0.], [True, True], 77., lam=1.)
        np.testing.assert_allclose(ret, [1., -1.])
        with self.assertRaises(ValueError): advantages([0.], [float("nan")], [False], 0.)
        with self.assertRaises(ValueError): advantages([0.], [], [False], 0.)


class GradientContracts(unittest.TestCase):
    def test_rewarded_action_probability_rises(self):
        logits = torch.nn.Parameter(torch.zeros(1, 3))
        selected = torch.tensor([1])
        old = logits.detach().log_softmax(-1)[:, 1]
        optimizer = torch.optim.SGD([logits], lr=.1)
        before = float(logits.softmax(-1)[0, 1].detach())
        loss, metrics = ppo_loss(logits, selected, torch.zeros(1), old,
                                 torch.ones(1), torch.ones(1), entropy_weight=0.)
        optimizer.zero_grad(); loss.backward(); optimizer.step()
        self.assertGreater(float(logits.softmax(-1)[0, 1].detach()), before)
        self.assertAlmostEqual(float(metrics['approximateKl']), 0.)

    def test_clipping_positive_and_negative_advantages(self):
        probs = torch.tensor([[.8, .2], [.2, .8]])
        loss, metrics = ppo_loss(probs.log(), torch.tensor([0, 0]), torch.zeros(2),
                                 torch.full((2,), .5).log(), torch.tensor([1., -1.]),
                                 torch.zeros(2), entropy_weight=0.)
        # Positive: min(1.6,1.2). Negative: min(-.4,-.8).
        self.assertAlmostEqual(float(loss), -.2, places=6)
        self.assertEqual(float(metrics['clipFraction']), 1.)


if __name__ == "__main__":
    unittest.main()
