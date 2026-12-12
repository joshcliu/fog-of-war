import tempfile
import unittest
from pathlib import Path
import numpy as np
import torch
from research.selfplay.model import Policy
from research.selfplay.private import CHANNELS, pad_actions
from research.selfplay.environment import Environment
from research.selfplay.sighting_policy import SightingPolicy, ARCHITECTURE, load_sighting
from research.selfplay.sighting_belief import sighting_planes
from research.selfplay.episodes import state_digest


class SightingPolicyContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls): torch.set_num_threads(1)

    def setUp(self):
        torch.manual_seed(47)
        self.original = Policy(32).eval()

    def test_warm_start_and_zero_channel_control_parity(self):
        before = state_digest(self.original)
        env = Environment()
        events = [env.events[True], env.events[False]]
        features = torch.tensor(np.stack([e.features for e in events]))
        actions, mask = pad_actions([events[0]])
        h0, s0 = self.original.observe(features, self.original.initial_state(2))
        y0, v0 = self.original.decision(h0[:1], s0[:1], torch.tensor(actions), torch.tensor(mask))
        for enabled in (False, True):
            model = SightingPolicy.from_policy(self.original, use_sightings=enabled)
            h, spatial = model.observe(features, model.initial_state(2))
            y, v = model.decision(h[:1], spatial[:1], torch.tensor(actions), torch.tensor(mask))
            torch.testing.assert_close(y, y0, atol=1e-6, rtol=1e-6)
            torch.testing.assert_close(v, v0, atol=1e-6, rtol=1e-6)
            torch.testing.assert_close(h[:, :32], h0, atol=1e-6, rtol=1e-6)
        self.assertEqual(state_digest(self.original), before)

    def test_cache_matches_independently_audited_belief_input(self):
        model = SightingPolicy.from_policy(self.original, use_sightings=True)
        x = torch.zeros(5, 2, CHANNELS, 8, 8)
        x[0, 0, 12, 3, 4] = 1; x[0, 0, 10, 3, 4] = 1
        x[4, 0, 12, 3, 4] = 1
        expected = sighting_planes(x); state = model.initial_state(2)
        for i, event in enumerate(x):
            state, _ = model.observe(event, state)
            torch.testing.assert_close(state[:, 32:96].long().reshape(2, 8, 8), expected[i, :, :8].argmax(1))
            torch.testing.assert_close(state[:, 96:].reshape(2, 8, 8)/64, expected[i, :, 8])
        self.assertTrue((model.initial_state(2)[:, 32:96] == 7).all())

    def test_sequence_prefix_and_batch_subset_isolation(self):
        model = SightingPolicy.from_policy(self.original, use_sightings=True)
        x = torch.zeros(3, 2, CHANNELS, 8, 8); x[0, 0, 12] = 1
        h, z = model.sequence(x); short, _ = model.sequence(x[:2])
        torch.testing.assert_close(h[:2], short)
        for i in (0, 1):
            alone, a = model.sequence(x[:, i:i+1])
            torch.testing.assert_close(h[:, i:i+1], alone)
            torch.testing.assert_close(z[:, i:i+1], a)

    def test_mode_is_hashed_and_checkpoint_metadata_checked(self):
        a = SightingPolicy.from_policy(self.original, use_sightings=True)
        b = SightingPolicy.from_policy(self.original, use_sightings=False)
        self.assertNotEqual(state_digest(a), state_digest(b))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'model.pt'
            checkpoint = dict(architecture=ARCHITECTURE, memorySize=32, useSightings=True, state=a.state_dict())
            torch.save(checkpoint, path); self.assertEqual(state_digest(a), state_digest(load_sighting(path)))
            checkpoint['useSightings'] = False; torch.save(checkpoint, path)
            with self.assertRaises(ValueError): load_sighting(path)

    def test_authentic_complete_games_and_ppo_cache_gradients(self):
        from research.selfplay.league import allocate, collect_opponents
        from research.selfplay.learner import audit_behavior, update
        from benchmarks.selfplay_foundation.audit_league import audit_collection
        model = SightingPolicy.from_policy(self.original, use_sightings=True)
        specs = allocate([910000201, 910000202], 1, ['original'], np.random.default_rng(11))
        episodes, report = collect_opponents(model, specs, {'original': self.original}, 'cpu', 2048, 60)
        before = state_digest(model)
        request = [dict(seed=s.seed, learnerWhite=s.learner_white, opponent=s.opponent) for s in specs]
        audit_collection(report, request, before, {'original': state_digest(self.original)})
        audit_behavior(model, episodes, before, 'cpu')
        optimizer = torch.optim.Adam(model.parameters(), lr=.0001)
        result = update(model, optimizer, episodes, before, np.random.default_rng(13), 'cpu', epochs=1, batch_players=2)
        self.assertGreater(result['optimizerSteps'], 0)
        self.assertGreater(float(model.encoder[0].weight[:, CHANNELS:].detach().abs().sum()), 0)
        self.assertTrue(all(p.grad is None for p in self.original.parameters()))
        self.assertFalse(model.sightings_enabled.requires_grad)

    def test_invalid_cache_state_rejected(self):
        model = SightingPolicy.from_policy(self.original)
        with self.assertRaises(ValueError): model.observe(torch.zeros(1, CHANNELS, 8, 8), torch.zeros(1, 32))


if __name__ == '__main__': unittest.main()
