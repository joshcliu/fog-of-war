"""Outcome accounting, balanced pairing, private telemetry and frozen argv checks."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]
from three_bot_comparison.match import outcome_status, audit_completeness, command_for
from three_bot_comparison.report import summarize, phase_stats, replay_selection
from run_three_bot_comparison import PLAN, schedule


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads(PLAN.read_text())

    def test_every_fresh_pair_has_both_colors(self):
        jobs = list(schedule(self.plan, 'screen'))
        self.assertEqual(len(jobs), 72)
        self.assertEqual(len({(p['id'], s, c) for p, s, c in jobs}), 72)
        self.assertEqual(len({s for p, s, c in jobs}), 36)
        for pair in self.plan['pairings']:
            subset = [(s, c) for p, s, c in jobs if p['id'] == pair['id']]
            self.assertEqual(len(subset), 24)
            self.assertEqual(sum(c == 'white' for s, c in subset), 12)
        self.assertFalse({s for p, s, c in jobs} & {s for p, s, c in schedule(self.plan, 'smoke')})

    def test_scored_timeout_requires_consistent_referee_evidence(self):
        replay = dict(result='1-0', reason='Time forfeit', failedSide='black',
                      studentReports=[dict(code='time_limit', phase='move', side='black')])
        self.assertEqual(outcome_status(replay), 'scored-time-forfeit')
        replay['studentReports'][0]['side'] = 'white'
        self.assertEqual(outcome_status(replay), 'review-required')
        replay['result'] = '*'
        self.assertEqual(outcome_status(replay), 'infrastructure-error')

    def test_illegal_move_is_not_ignored_as_timeout(self):
        self.assertEqual(outcome_status(dict(result='0-1', failedSide='white',
            reason='Illegal move: e1e3', studentReports=[])), 'review-required')

    def test_missing_accepted_telemetry_rejected_even_after_forfeit(self):
        replay = dict(frames=[{}, {}, {}, {}], failedSide='black')
        self.assertFalse(audit_completeness(replay, {'white': [{}, {}], 'black': [{}]}))
        self.assertTrue(audit_completeness(replay, {'white': [{}], 'black': [{}]}))
        self.assertFalse(audit_completeness(replay, {'white': [{}, {}], 'black': [{}, {}]}))
        self.assertTrue(audit_completeness(replay, {'white': [{}, {}, {}], 'black': [{}]}))

    def test_partial_pair_does_not_contribute_to_paired_interval(self):
        def game(seed, color, score, failure=None):
            return dict(seed=seed, color=color, score=score, failure=failure)
        games = [game(1, 'white', 0, 'white'), game(1, 'black', 1), game(2, 'white', 1)]
        report = summarize(games)
        self.assertEqual(report['points'], 2)
        self.assertEqual(report['completePairs'], 1)
        self.assertEqual(report['candidateForfeits'], 1)
        self.assertIsNone(report['pairedBootstrap95'])

    def test_stale_recovery_fails_even_with_legal_accepted_move(self):
        replay = dict(frames=[{}, {}])
        self.assertTrue(audit_completeness(replay, {'white': [dict(auxRecoveryCommitted=True,
                                            auxCurrentEndpoint=False)], 'black': []}))

    def test_frozen_auxiliary_flags_match_100_game_candidate(self):
        previous = json.loads((ROOT/'benchmarks/plans/sketch5-aux-recovery-100-v2-2026-10-28.json').read_text())
        aux = self.plan['bots']['auxiliary']
        self.assertEqual(aux['flags'], previous['candidate']['flags'])
        self.assertEqual(aux['root'], previous['candidateRoot'])
        cmd = command_for('auxiliary', aux, 123, Path('/tmp/metrics'), {})
        self.assertEqual(cmd[1:-4], aux['flags'])
        self.assertEqual(cmd[-4:], ['--seed', '123', '--metrics', '/tmp/metrics'])

    def test_frozen_incumbent_flags_match_original_comparison(self):
        previous = json.loads((ROOT/'benchmarks/plans/sketch5-misty-incumbent-2026-10-29.json').read_text())
        self.assertEqual(self.plan['bots']['incumbent']['flags'], previous['incumbentFlags'])

    def test_misty_reuses_adapter_and_venv_without_resolving(self):
        installation = dict(python='/some/venv/bin/python', stockfish='/sf18')
        cmd = command_for('misty', {}, 123, Path('/tmp/metrics'), installation)
        self.assertEqual(cmd[0], installation['python'])
        self.assertEqual(Path(cmd[1]).name, 'adapter.py')
        self.assertNotIn('--enable-recovery', cmd)

    def test_missing_fallback_field_is_not_claimed_to_be_zero(self):
        stats = phase_stats([{'decisionSeconds': 1}, {'decisionSeconds': 2}])
        self.assertEqual(stats['fallbackFieldPresent'], 0)
        self.assertEqual(stats['timings']['decisionSeconds']['mean'], 1.5)
        self.assertEqual(phase_stats([{'auxRecoveryCommitted': True}])['recoveryDecisions'], 1)

    def test_replay_selection_uses_losing_players_private_view(self):
        g = dict(pairing='a-b', candidate='a', opponent='b', seed=1, color='black',
                 score=0., failure=None, plies=7, replay='r.json')
        selection = replay_selection([g])
        self.assertEqual(next(r for r in selection if r['category']=='shortest-loss')['view'], 'black')
        self.assertEqual(next(r for r in selection if r['category']=='median-length-win')['view'], 'white')


if __name__ == '__main__':
    unittest.main()
