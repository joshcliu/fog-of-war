"""Failure-inclusive accounting, immutable schedule, and real referee fault tests."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from referee import run_match
from run_three_bot_comparison import schedule
from run_three_bot_continuation import PLAN
from three_bot_comparison.continuation_rules import inclusive_outcome, inclusive_summary, remaining_jobs


class ContinuationTests(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads(PLAN.read_text())

    def failure(self, code='exited', reason='Bot exited', side='black', phase='move'):
        return dict(result='1-0' if side == 'black' else '0-1', reason=reason, failedSide=side,
                    studentReports=[dict(code=code, phase=phase, side=side)])

    def test_crash_and_timeout_are_losses_for_either_bot(self):
        for side in ('black', 'white'):
            for code, reason in [('exited', 'Bot exited'), ('time_limit', 'Time forfeit'),
                                 ('illegal_move', 'Illegal move: e1e3')]:
                self.assertEqual(inclusive_outcome(self.failure(code, reason, side)), 'scored-bot-forfeit')

    def test_bad_result_report_or_phase_still_stops(self):
        r = self.failure(); r['result'] = '0-1'
        self.assertEqual(inclusive_outcome(r), 'review-required')
        r = self.failure(); r['studentReports'][0]['side'] = 'white'
        self.assertEqual(inclusive_outcome(r), 'review-required')
        r = self.failure('time_limit', 'Time forfeit', phase='initialization')
        self.assertEqual(inclusive_outcome(r), 'review-required')
        r = self.failure(); r['result'] = '*'
        self.assertEqual(inclusive_outcome(r), 'infrastructure-error')
        r = self.failure('protocol_failure', 'Bot startup failed: missing executable')
        self.assertEqual(inclusive_outcome(r), 'review-required')
        r = self.failure(); r['reason'] = 'Infrastructure turn isolation failure'
        self.assertEqual(inclusive_outcome(r), 'review-required')

    def test_new_policy_does_not_weaken_old_policy(self):
        from three_bot_comparison.match import outcome_status
        self.assertEqual(outcome_status(self.failure()), 'review-required')

    def test_original_loss_kept_once_leaves_71_unplayed_games(self):
        old = json.loads((ROOT/self.plan['previousOutput']/'screen-summary.json').read_text())['games']
        jobs = remaining_jobs(self.plan, schedule, old)
        self.assertEqual(len(old), 1); self.assertEqual(len(jobs), 71)
        self.assertEqual((jobs[0][0]['id'], jobs[0][1], jobs[0][2]), ('misty-auxiliary', 1021101, 'white'))
        self.assertNotIn(('misty-auxiliary', 1021101, 'black'), [(p['id'], s, c) for p, s, c in jobs])
        with self.assertRaises(ValueError):
            remaining_jobs(self.plan, schedule, old+old)
        with self.assertRaises(ValueError):
            remaining_jobs(self.plan, schedule, [dict(old[0], seed=0)])

    def test_bots_and_resources_unchanged(self):
        old = json.loads((ROOT/self.plan['amendmentOf']).read_text())
        for key in ('bots', 'pairings', 'screen', 'resources'):
            self.assertEqual(old[key], self.plan[key])

    def test_primary_score_includes_crash_and_timeout(self):
        games = [dict(seed=1, color='white', score=0., failure='white', failureCode='exited'),
                 dict(seed=1, color='black', score=0., failure='black', failureCode='time_limit'),
                 dict(seed=2, color='white', score=1., failure=None)]
        report = inclusive_summary(games)
        self.assertEqual(report['points'], 1.); self.assertEqual(report['games'], 3)
        self.assertEqual(report['candidateForfeits'], 2)
        self.assertEqual(report['failureTypes'], dict(exited=1, time_limit=1))
        self.assertEqual(report['nonForfeitDiagnostic']['points'], 1.)
        self.assertEqual(report['nonForfeitDiagnostic']['games'], 1)

    def test_real_referee_process_exit_is_scored(self):
        # No chess engine, just a ready bot that exits on its first clock prompt.
        script = "import sys\nsys.stdin.readline();sys.stdin.readline();print('ready',flush=True)\nfor line in sys.stdin:\n if len(line.strip())!=64:sys.exit(7)\n"
        command = [sys.executable, '-u', '-c', script]
        replay = run_match(command, command, base=1, increment=0, max_plies=2)
        self.assertEqual(replay['failedSide'], 'white')
        self.assertEqual(replay['studentReports'][0]['code'], 'exited')
        self.assertEqual(inclusive_outcome(replay), 'scored-bot-forfeit')

    def test_real_referee_timeout_is_scored(self):
        script = "import sys,time\nsys.stdin.readline();sys.stdin.readline();print('ready',flush=True)\nfor line in sys.stdin:\n if len(line.strip())!=64:time.sleep(2)\n"
        command = [sys.executable, '-u', '-c', script]
        replay = run_match(command, command, base=.1, increment=0, max_plies=2)
        self.assertEqual(replay['studentReports'][0]['code'], 'time_limit')
        self.assertEqual(inclusive_outcome(replay), 'scored-bot-forfeit')


if __name__ == '__main__':
    unittest.main()
