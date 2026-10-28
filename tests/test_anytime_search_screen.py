"""Guard independent seed pairing and the exact already-qualified candidate."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'benchmarks'))
from run_anytime_search_screen import PLAN, command_for, paired_scores


class ScreenTests(unittest.TestCase):
    def games(self):
        return [{'seed': s, 'color': color, 'score': score}
            for s in range(81301, 81313) for color, score in [('black', 1), ('white', .5)]]

    def test_balanced_draws_and_input_order(self):
        self.assertEqual(paired_scores(self.games()[::-1], [81301, 81312]), [.75] * 12)

    def test_missing_or_duplicate_color_rejected(self):
        with self.assertRaises(ValueError):
            paired_scores(self.games()[:-1], [81301, 81312])
        games = self.games()
        games[1]['color'] = 'black'
        with self.assertRaises(ValueError):
            paired_scores(games, [81301, 81312])

    def test_complete_but_unregistered_seed_pairs_rejected(self):
        games = self.games()
        games[-1]['seed'] = games[-2]['seed'] = 99999
        with self.assertRaises(ValueError):
            paired_scores(games, [81301, 81312])

    def test_command_matches_frozen_screen_configuration(self):
        plan = json.loads(PLAN.read_text())
        command = list(map(str, command_for(plan, 81301, 'black', Path('/tmp/game'))))
        for flag, value in [('--worlds', '4096'), ('--opponent-worlds', '256'),
                            ('--seconds', '1'), ('--base-time', '180'), ('--increment', '2')]:
            self.assertEqual(command.count(flag), 1)
            self.assertEqual(command[command.index(flag) + 1], value)
        args = [x.split('=', 1)[1] for x in command if x.startswith('--candidate-arg=')]
        self.assertEqual(args, ['--aux-recovery', '--budget-model', '--model-particles', '4096',
                              '--model-cap', '0.25', '--anytime-search'])


if __name__ == '__main__':
    unittest.main()
