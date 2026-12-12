"""Frozen-opponent plumbing contracts; run only under its remote preflight."""
import copy
import hashlib
import unittest

import numpy as np
import torch

from research.selfplay.league import MatchSpec, allocate, collect_opponents
from research.selfplay.model import Policy
from research.selfplay.episodes import BatchAborted, state_digest
from research.selfplay.learner import audit_behavior, update
from research.selfplay.private import PrivateStream, pad_actions
from benchmarks.selfplay_foundation.audit_evaluation import private_bytes
from referee import FowBoard, observation
from uniform_random import ObservationTracker
import chess


class LeagueContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(1); torch.manual_seed(75910001)
        cls.learner = Policy().eval()
        torch.manual_seed(75910002); cls.past = Policy().eval()
        cls.specs = allocate(list(range(75910101, 75910105)), 1, ['past'], np.random.default_rng(75910201))
        cls.data, cls.report = collect_opponents(cls.learner, cls.specs, {'past': cls.past}, 'cpu', 1024, 120.)

    def test_balanced_allocation_fixed_before_play(self):
        seeds = list(range(75910301, 75910365))
        a = allocate(seeds, 8, ['old', 'new'], np.random.default_rng(75910401))
        b = allocate(seeds, 8, ['old', 'new'], np.random.default_rng(75910401))
        self.assertEqual(a, b); self.assertEqual(len(a), 64)
        self.assertEqual(sum(s.opponent == 'current' for s in a), 48)
        for label in ('current', 'old', 'new'):
            white = sum(s.opponent == label and s.learner_white for s in a)
            black = sum(s.opponent == label and not s.learner_white for s in a)
            self.assertEqual(white, black)
        with self.assertRaises(ValueError): allocate(seeds, 1, [], np.random.default_rng(1))
        with self.assertRaises(ValueError): allocate(seeds, 1, ['current'], np.random.default_rng(1))
        with self.assertRaises(ValueError): allocate(seeds[:-1], 1, ['x'], np.random.default_rng(1))

    def test_only_designated_learner_is_trainable(self):
        self.assertEqual(len(self.data), len(self.specs))
        self.assertEqual([(e.seed, e.side) for e in self.data], [(s.seed, s.learner_white) for s in self.specs])
        self.assertFalse(self.report['opponentEpisodesTrainable'])
        self.assertTrue(self.report['allInitialGamesFinished'])
        self.assertEqual(self.report['behaviorDigest'], state_digest(self.learner))
        self.assertEqual(self.report['opponentDigests']['past'], state_digest(self.past))
        audit_behavior(self.learner, self.data, state_digest(self.learner), 'cpu')
        for e, game in zip(self.data, self.report['games']):
            self.assertEqual(e.reward, 2 * game['learnerPoints'] - 1)

    def test_independent_private_history_and_frozen_opponent_replay(self):
        for episode, game, spec in zip(self.data, self.report['games'], self.specs):
            board = FowBoard(); own_tracker = ObservationTracker(spec.learner_white)
            own_move = None; history = hashlib.sha256(); records = iter(game['learnerDecisions'])
            opponent = self.learner if spec.opponent == 'current' else self.past
            other_stream = PrivateStream(not spec.learner_white); hidden = opponent.initial_state(1)
            rng = np.random.default_rng(np.random.SeedSequence([spec.seed, int(spec.learner_white), 1]))
            with torch.no_grad():
                for ply, uci in enumerate(game['moves']):
                    data = private_bytes(observation(board, spec.learner_white), spec.learner_white,
                        ply, own_move, own_tracker); own_move = None; history.update(data)
                    self.assertEqual(data, episode.features[ply].tobytes())
                    event = other_stream.observe(observation(board, not spec.learner_white))
                    hidden, spatial = opponent.observe(torch.from_numpy(np.stack([event.features])), hidden)
                    move = chess.Move.from_uci(uci)
                    if board.turn == spec.learner_white:
                        record = next(records)
                        self.assertEqual(record['privateHistorySha256'], history.hexdigest())
                        self.assertEqual(record['move'], uci)
                        own_tracker.record_move(move); own_move = move; history.update(uci.encode())
                    else:
                        actions, mask = pad_actions([event])
                        logits, _ = opponent.decision(hidden, spatial, torch.from_numpy(actions), torch.from_numpy(mask))
                        p = logits.log_softmax(-1).exp()[0].numpy().astype(np.float64); p /= p.sum()
                        expected = event.moves[int(rng.choice(len(p), p=p))]
                        self.assertEqual(expected, uci); other_stream.record_move(uci)
                    board.push(move)
            self.assertIsNone(next(records, None))

    def test_learner_update_cannot_modify_snapshot(self):
        learner = copy.deepcopy(self.learner); snapshot_digest = state_digest(self.past)
        result = update(learner, torch.optim.Adam(learner.parameters(), lr=1e-4), self.data,
            state_digest(learner), np.random.default_rng(75910501), 'cpu', epochs=1, batch_players=2)
        self.assertGreater(result['optimizerSteps'], 0)
        self.assertNotEqual(state_digest(learner), state_digest(self.learner))
        self.assertEqual(state_digest(self.past), snapshot_digest)
        self.assertTrue(all(p.grad is None for p in self.past.parameters()))

    def test_current_and_identical_snapshot_produce_same_games(self):
        seeds = [75910601, 75910602]
        current = [MatchSpec(seed, side, 'current') for seed, side in zip(seeds, (True, False))]
        frozen = [MatchSpec(seed, side, 'copy') for seed, side in zip(seeds, (True, False))]
        clone = copy.deepcopy(self.learner)
        a, ar = collect_opponents(self.learner, current, {}, 'cpu', 1024, 120.)
        b, br = collect_opponents(self.learner, frozen, {'copy': clone}, 'cpu', 1024, 120.)
        self.assertEqual([g['moves'] for g in ar['games']], [g['moves'] for g in br['games']])
        for x, y in zip(a, b):
            np.testing.assert_array_equal(x.features, y.features)
            np.testing.assert_array_equal(x.selected, y.selected)
            np.testing.assert_allclose(x.logprob, y.logprob, atol=1e-5)

    def test_no_cross_batch_recurrent_or_rng_state(self):
        data, report = collect_opponents(self.learner, self.specs, {'past': self.past}, 'cpu', 1024, 120.)
        self.assertEqual([g['moves'] for g in report['games']], [g['moves'] for g in self.report['games']])
        for a, b in zip(data, self.data): np.testing.assert_array_equal(a.features, b.features)

    def test_cutoff_preserves_unfinished_without_training(self):
        with self.assertRaises(BatchAborted) as caught:
            collect_opponents(self.learner, [MatchSpec(75910701, True, 'past')], {'past': self.past}, 'cpu', 1, 30.)
        self.assertFalse(caught.exception.audit['trainable'])
        self.assertEqual(len(caught.exception.audit['unfinished']), 1)
        self.assertIsNone(caught.exception.audit['unfinished'][0]['terminal'])

    def test_missing_opponent_and_aliased_snapshot_rejected(self):
        spec = [MatchSpec(75910801, True, 'past')]
        with self.assertRaises(ValueError): collect_opponents(self.learner, spec, {}, 'cpu', 10, 10.)
        with self.assertRaises(ValueError): collect_opponents(self.learner, spec, {'past': self.learner}, 'cpu', 10, 10.)
        with self.assertRaises(ValueError): collect_opponents(self.learner, spec * 2, {'past': self.past}, 'cpu', 10, 10.)


if __name__ == '__main__': unittest.main()
