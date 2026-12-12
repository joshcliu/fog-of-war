"""Private recurrent-context diagnostic contracts; no game-strength claim."""
import unittest
import numpy as np
import torch
from research.selfplay.model import Policy
from research.selfplay.private_policy_probe import snapshot, compare


class AdditiveFixture(Policy):
    def __init__(self):
        torch.nn.Module.__init__(self); self.memory_size = 1
    def initial_state(self, batch_size, device=None): return torch.zeros(batch_size, 1, device=device)
    def observe(self, features, hidden):
        return hidden + features[:, 0, 0, 0, None], torch.zeros(len(features), 64, 32, device=features.device)
    def decision(self, hidden, spatial, actions, mask):
        return torch.cat((hidden, -hidden), dim=1), hidden[:, 0].tanh()


class MemoryProbeContracts(unittest.TestCase):
    def setUp(self):
        torch.set_num_threads(1); torch.manual_seed(78910001)
        self.model = Policy().eval()
        self.history = np.random.default_rng(78910002).uniform(0, 1, (5, 23, 8, 8)).astype(np.float32)
        self.actions = np.array([[0, 8, 0], [1, 18, 0]], dtype=np.int64)

    def test_full_and_covering_window_agree(self):
        a = snapshot(self.model, self.history, self.actions, 'cpu')
        b = snapshot(self.model, self.history, self.actions, 'cpu', 16)
        self.assertEqual(a, b); self.assertEqual(compare(a, b)['totalVariation'], 0)

    def test_current_event_has_no_retained_prefix_state(self):
        changed = self.history.copy(); changed[:-1] *= 0
        a = snapshot(self.model, self.history, self.actions, 'cpu', 1)
        b = snapshot(self.model, changed, self.actions, 'cpu', 1)
        self.assertEqual(a, b)

    def test_known_history_effect_and_exact_window(self):
        history = np.zeros((4, 23, 8, 8), dtype=np.float32)
        history[:, 0, 0, 0] = [1, 2, 3, 4]
        model = AdditiveFixture(); full = snapshot(model, history, self.actions, 'cpu')
        last2 = snapshot(model, history, self.actions, 'cpu', 2)
        np.testing.assert_allclose(full['logprob'], torch.tensor([10., -10.]).log_softmax(-1).numpy())
        np.testing.assert_allclose(last2['logprob'], torch.tensor([7., -7.]).log_softmax(-1).numpy())
        self.assertEqual(last2['eventsUsed'], 2); self.assertGreater(compare(full, last2)['totalVariation'], 0)

    def test_invalid_or_nonprivate_input_shape_rejected(self):
        for history in [self.history[:0], np.ones((8, 8)), np.full_like(self.history, np.nan)]:
            with self.assertRaises(ValueError): snapshot(self.model, history, self.actions, 'cpu')
        for window in [0, -1, True, 1.5]:
            with self.assertRaises(ValueError): snapshot(self.model, self.history, self.actions, 'cpu', window)
        with self.assertRaises(ValueError): snapshot(self.model, self.history, self.actions[:0], 'cpu')


if __name__ == '__main__': unittest.main()
