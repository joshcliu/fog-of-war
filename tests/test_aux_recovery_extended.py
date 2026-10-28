"""The extension must preserve the seed pair as its statistical sampling unit."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'benchmarks'))
from run_aux_recovery_extended import paired_scores


class PairedScoresTests(unittest.TestCase):
    def games(self):
        return [{'seed': 81001+i, 'color': color, 'score': score}
                for i in range(50) for color, score in [('black', 1.), ('white', .5)]]

    def test_draws_and_reversed_input_keep_pair_mean(self):
        self.assertEqual(paired_scores(self.games()[::-1]), [.75] * 50)

    def test_incomplete_pair_is_rejected(self):
        with self.assertRaises(ValueError):
            paired_scores(self.games()[:-1])

    def test_repeated_color_is_rejected(self):
        games = self.games()
        games[1]['color'] = 'black'
        with self.assertRaises(ValueError):
            paired_scores(games)

    def test_seed_replacement_is_rejected(self):
        games = self.games()
        games[-1]['seed'] += 1
        with self.assertRaises(ValueError):
            paired_scores(games)


if __name__ == '__main__':
    unittest.main()
