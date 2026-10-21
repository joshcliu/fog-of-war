"""Numerical and grouping checks for the small learned evaluator pipeline."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from benchmarks.fog_value_train import FEATURES, load, fit_model, scores, sigmoid, arrays, cluster_difference


class FogValueTrainingTests(unittest.TestCase):
    def fixture(self):
        rows = []
        for i, sf in enumerate(np.linspace(-2., 2., 24)):
            signal = (-1.) ** i
            features = [float(sf)] + [0.] * 13
            features[9] = signal
            label = float(sigmoid(.4 * sf + 1.2 * signal))
            rows.append({'game': 'g' + str(i), 'group': 'seed' + str(i // 2),
                         'features': features, 'label': label, 'sf': float(np.tanh(sf / 2.))})
        return rows

    def test_recovers_added_signal(self):
        rows = self.fixture()
        beta, _ = fit_model(rows, [0, 9], 1e-6)
        self.assertAlmostEqual(beta[0], .4, places=3)
        self.assertAlmostEqual(beta[9], 1.2, places=3)
        x, _, _ = arrays(rows)
        self.assertLess(scores(rows, sigmoid(x @ beta))['logLoss'],
                        scores(rows, sigmoid(x[:, 0]))['logLoss'])

    def test_long_game_does_not_gain_weight(self):
        rows = self.fixture()
        beta, _ = fit_model(rows, [0, 9], .01)
        duplicated = rows + [dict(rows[0]) for _ in range(31)]
        other, _ = fit_model(duplicated, [0, 9], .01)
        np.testing.assert_allclose(beta, other, atol=1e-10)

    def test_difference_clusters_seed_pairs(self):
        rows = self.fixture()
        x, _, _ = arrays(rows)
        report = cluster_difference(rows, sigmoid(x[:, 0]), sigmoid(.4*x[:, 0]+1.2*x[:, 9]), 200)
        self.assertEqual(report['groups'], 12)
        self.assertGreater(report['mean'], 0.)

    def test_history_terminal_row_is_excluded(self):
        rows = self.fixture()[:2]
        rows[0].update(split='validation', remainingPlies=0)
        rows[1].update(split='validation', remainingPlies=5)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'data.json'
            path.write_text(json.dumps({'features': FEATURES, 'rows': rows}))
            filtered = load(path, 'validation')
            self.assertEqual(filtered['historyTerminalRowsExcluded'], 1)
            self.assertEqual([r['game'] for r in filtered['rows']], [rows[1]['game']])
            with self.assertRaises(ValueError):
                load(path, 'train')


if __name__ == '__main__':
    unittest.main()
