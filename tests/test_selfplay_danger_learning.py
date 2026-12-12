"""Local mechanism contracts, not a trained bot or strength evaluation."""
import copy
import math
from pathlib import Path
import tempfile
import unittest

import numpy as np
import torch

from research.selfplay.bot import load
from research.selfplay.danger_learning import DangerHead, prediction_loss, replay_with_danger, update
from research.selfplay.episodes import PlayerEpisode, state_digest
from research.selfplay.environment import Environment
from research.selfplay.league import allocate, collect_opponents
from research.selfplay.learner import replay, update as base_update
from research.selfplay.model import Policy
from research.selfplay.private import pad_actions
from benchmarks.selfplay_foundation.annotate_danger_batch import annotate


def scripted_danger(policy):
    """Reachable, forced-choice fixture: Black can capture/block the checking queen.

    Choices are scripted for mechanics, not samples from the recorded policy.
    This fixture is never exported as on-policy research or strength evidence.
    """
    env = Environment(); histories = {True: [], False: []}; records = {True: [], False: []}
    hidden = policy.initial_state(2)
    with torch.no_grad():
        for move in ['e2e4', 'e7e5', 'd1h5', 'b8c6', 'h5e5', 'a7a6']:
            events = [env.events[side] for side in (True, False)]
            for side, event in zip((True, False), events): histories[side].append(event.features)
            hidden, spatial = policy.observe(torch.from_numpy(np.stack([e.features for e in events])), hidden)
            side = env.side_to_move; row = 0 if side else 1; event = events[row]
            actions, mask = pad_actions([event])
            logits, value = policy.decision(hidden[row:row+1], spatial[row:row+1],
                                            torch.from_numpy(actions), torch.from_numpy(mask))
            selected = event.moves.index(move)
            records[side].append((len(env.moves), event.actions, selected,
                float(logits.log_softmax(-1)[0, selected]), float(value[0])))
            _, rewards = env.step(move)
    episodes = []
    for side in (True, False):
        rows = records[side]
        episodes.append(PlayerEpisode(80500101, side, np.stack(histories[side]),
            np.asarray([r[0] for r in rows]), tuple(r[1] for r in rows),
            np.asarray([r[2] for r in rows]), np.asarray([r[3] for r in rows], dtype=np.float32),
            np.asarray([r[4] for r in rows], dtype=np.float32), rewards[side]))
    return episodes, [dict(seed=80500101, **env.audit())]


class DangerLearningContracts(unittest.TestCase):
    def setUp(self):
        torch.set_num_threads(1); torch.manual_seed(80500001)
        self.policy = Policy().eval(); self.head = DangerHead().eval()
        self.episodes, self.games = scripted_danger(self.policy)
        self.labels = annotate(self.episodes, self.games)

    def test_complete_private_transcript_targets_and_terminal_action(self):
        self.assertEqual(len(self.labels), 2)
        self.assertEqual(int(self.labels[1].labels[-1][self.episodes[1].selected[-1]]), 1)
        self.assertGreater(int(self.labels[1].labels[-1].sum()), 0)
        self.assertLess(int(self.labels[1].labels[-1].sum()), len(self.labels[1].labels[-1]))
        for episode, target in zip(self.episodes, self.labels):
            target.validate(episode)
            self.assertEqual(sum(len(x) for x in target.labels), sum(len(a) for a in episode.actions))
        broken = copy.deepcopy(self.games); broken[0]['moves'].pop()
        with self.assertRaises(ValueError):
            annotate(self.episodes, broken)
        changed = copy.deepcopy(self.episodes); changed[0].features[1, 0, 0, 0] = 17
        with self.assertRaises(ValueError):
            annotate(changed, self.games)

    def test_labels_cannot_reorder_actions_or_cross_games(self):
        target = copy.deepcopy(self.labels[0]); target.actions[0][[0, 1]] = target.actions[0][[1, 0]]
        with self.assertRaises(ValueError): target.validate(self.episodes[0])
        with self.assertRaises(ValueError): self.labels[1].validate(self.episodes[0])
        target = copy.deepcopy(self.labels[0]); target.labels[0][0] = 2
        with self.assertRaises(ValueError): target.validate(self.episodes[0])
        target = copy.deepcopy(self.labels[0]); target.steps[0] += 1
        with self.assertRaises(ValueError): target.validate(self.episodes[0])

    def test_private_replay_and_actor_independent_of_targets_and_head(self):
        expected = replay(self.policy, self.episodes, 'cpu')
        actual = replay_with_danger(self.policy, self.head, self.episodes, self.labels, 'cpu')
        for a, b in zip(expected, actual[:3]): torch.testing.assert_close(a, b, rtol=0, atol=0)
        changed = copy.deepcopy(self.labels)
        for target in changed:
            for values in target.labels: values[:] = 1 - values
        with torch.no_grad():
            for parameter in self.head.parameters(): parameter.add_(1.)
        again = replay_with_danger(self.policy, self.head, self.episodes, changed, 'cpu')
        for a, b in zip(expected, again[:3]): torch.testing.assert_close(a, b, rtol=0, atol=0)
        self.assertFalse(torch.equal(actual[3], again[3]))

    def test_zero_coefficient_exact_optimizer_and_policy_parity(self):
        control = copy.deepcopy(self.policy); candidate = copy.deepcopy(self.policy)
        first = torch.optim.Adam(control.parameters(), lr=1e-4)
        second = torch.optim.Adam(candidate.parameters(), lr=1e-4)
        before = state_digest(control); head_before = state_digest(self.head)
        args = dict(epochs=2, batch_players=1)
        a = base_update(control, first, self.episodes, before, np.random.default_rng(80500002), 'cpu', **args)
        b = update(candidate, second, self.episodes, before, np.random.default_rng(80500002), 'cpu',
                   head=self.head, targets=None, coefficient=0., **args)
        self.assertEqual(a, b); self.assertEqual(state_digest(control), state_digest(candidate))
        self.assertEqual(state_digest(self.head), head_before)
        for left, right in zip(first.state.values(), second.state.values()):
            for key in left: torch.testing.assert_close(left[key], right[key], rtol=0, atol=0)

    def test_masked_loss_weights_decisions_equally_and_ignores_padding(self):
        logits = torch.tensor([[0., float('nan')], [0., 0.]], requires_grad=True)
        labels = torch.tensor([[1., float('nan')], [0., 1.]])
        mask = torch.tensor([[True, False], [True, True]])
        loss = prediction_loss(logits, labels, mask)
        self.assertAlmostEqual(float(loss.detach()), math.log(2), places=6)
        loss.backward()
        torch.testing.assert_close(logits.grad, torch.tensor([[-.25, 0.], [.125, -.125]]))
        with self.assertRaises(ValueError): prediction_loss(logits, labels, torch.zeros_like(mask))
        with self.assertRaises(ValueError): prediction_loss(logits, labels + 2, mask)

    def test_auxiliary_gradient_reaches_passive_private_history_not_actor_head(self):
        episode = self.episodes[0]
        features = torch.from_numpy(episode.features.copy()).unsqueeze(1).requires_grad_(True)
        states, spatial = self.policy.sequence(features)
        actions = torch.from_numpy(episode.actions[-1].copy()).unsqueeze(0)
        danger = self.head(self.policy, states[-1], spatial[-1], actions)
        labels = torch.from_numpy(self.labels[0].labels[-1].astype(np.float32)).unsqueeze(0)
        prediction_loss(danger, labels, torch.ones_like(labels, dtype=torch.bool)).backward()
        self.assertGreater(float(features.grad[1].abs().sum()), 0.)
        self.assertGreater(sum(float(p.grad.abs().sum()) for p in self.policy.memory.parameters()), 0.)
        self.assertTrue(all(p.grad is None for p in self.policy.actor.parameters()))
        self.assertTrue(all(p.grad is None for p in self.policy.value.parameters()))
        self.assertGreater(sum(float(p.grad.abs().sum()) for p in self.head.parameters()), 0.)

    def test_head_action_permutation_equivariance(self):
        episode = self.episodes[0]
        states, spatial = self.policy.sequence(torch.from_numpy(episode.features.copy()).unsqueeze(1))
        actions = torch.from_numpy(episode.actions[-1].copy()).unsqueeze(0)
        reverse = torch.arange(actions.shape[1] - 1, -1, -1)
        a = self.head(self.policy, states[-1], spatial[-1], actions)
        b = self.head(self.policy, states[-1], spatial[-1], actions[:, reverse])
        torch.testing.assert_close(a[:, reverse], b)

    def test_joint_update_and_deployment_unchanged_actor_format(self):
        before = state_digest(self.policy); auxiliary_before = state_digest(self.head)
        optimizer = torch.optim.Adam(list(self.policy.parameters()) + list(self.head.parameters()), lr=1e-4)
        result = update(self.policy, optimizer, self.episodes, before, np.random.default_rng(80500003),
                        'cpu', head=self.head, targets=self.labels, coefficient=.1, epochs=2, batch_players=2)
        self.assertGreater(result['optimizerSteps'], 0)
        self.assertNotEqual(state_digest(self.policy), before)
        self.assertNotEqual(state_digest(self.head), auxiliary_before)
        self.assertFalse(result['inferenceGuard'])
        self.assertTrue(all(np.isfinite(r['dangerLoss']) for r in result['minibatches']))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'actor.pt'
            torch.save(dict(state=self.policy.state_dict(), memorySize=128, trainingUpdates=2), path)
            self.assertEqual(state_digest(load(path)), state_digest(self.policy))
            self.assertFalse(any('danger' in name for name in load(path).state_dict()))

    def test_joint_optimizer_ownership_and_kl_stop(self):
        before = state_digest(self.policy)
        wrong = torch.optim.Adam(self.policy.parameters(), lr=1e-4)
        with self.assertRaises(ValueError):
            update(self.policy, wrong, self.episodes, before, np.random.default_rng(80500004), 'cpu',
                   head=self.head, targets=self.labels, coefficient=.1)
        optimizer = torch.optim.Adam(list(self.policy.parameters()) + list(self.head.parameters()), lr=1e-4)
        head_before = state_digest(self.head)
        # Force the existing PPO safety threshold to reject its first minibatch.
        result = update(self.policy, optimizer, self.episodes, before, np.random.default_rng(80500005),
            'cpu', head=self.head, targets=self.labels, coefficient=.1, max_kl=-1.)
        self.assertEqual(result['optimizerSteps'], 0)
        self.assertEqual(state_digest(self.policy), before)
        self.assertEqual(state_digest(self.head), head_before)

    def test_synthetic_frozen_features_can_fit_labels_without_changing_actor(self):
        episode = self.episodes[1]
        with torch.no_grad():
            states, spatial = self.policy.sequence(torch.from_numpy(episode.features.copy()).unsqueeze(1))
        before = state_digest(self.policy)
        for p in self.policy.parameters(): p.requires_grad_(False)
        actions = torch.from_numpy(episode.actions[-1].copy()).unsqueeze(0)
        labels = torch.from_numpy(self.labels[1].labels[-1].astype(np.float32)).unsqueeze(0)
        mask = torch.ones_like(labels, dtype=torch.bool)
        optimizer = torch.optim.Adam(self.head.parameters(), lr=.01)
        losses = []
        for _ in range(40):
            optimizer.zero_grad()
            loss = prediction_loss(self.head(self.policy, states[-1], spatial[-1], actions), labels, mask)
            losses.append(float(loss.detach())); loss.backward(); optimizer.step()
        self.assertLess(losses[-1], losses[0] * .1)
        self.assertEqual(state_digest(self.policy), before)

    def test_complete_on_policy_collection_annotations_align_both_colors(self):
        specs = allocate([80500201, 80500202], 0, [], np.random.default_rng(80500203))
        episodes, report = collect_opponents(self.policy, specs, {}, 'cpu', 2048, 120.)
        before = state_digest(self.policy)
        labels = annotate(episodes, report['games'])
        self.assertEqual([e.side for e in episodes], [True, False])
        for episode, target in zip(episodes, labels): target.validate(episode)
        self.assertEqual(state_digest(self.policy), before)
        actual = replay_with_danger(self.policy, self.head, episodes, labels, 'cpu')
        expected = replay(self.policy, episodes, 'cpu')
        for a, b in zip(actual[:3], expected): torch.testing.assert_close(a, b, rtol=0, atol=0)


if __name__ == '__main__': unittest.main()
