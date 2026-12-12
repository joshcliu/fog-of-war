"""Corruption checks on preserved preflight records; no new games or policies."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from benchmarks.selfplay_foundation.audit_league import audit_collection

ROOT = Path(__file__).resolve().parents[1]


class LeagueAuditContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = ROOT / 'results/sketch5-selfplay-league-preflight-2026-11-10-v1/historical-quarter'
        cls.report = json.loads((folder / 'collection.json').read_text())
        cls.request = json.loads((folder / 'request.json').read_text())

    def check_report(self, report, request):
        return audit_collection(report, request, self.report['behaviorDigest'], self.report['opponentDigests'])

    def test_preserved_private_episodes(self):
        result = self.check_report(self.report, self.request)
        self.assertEqual(result['games'], 64)
        self.assertEqual(result['privateDecisions'], 1204)

    def test_live_tuple_and_serialized_terminal_agree(self):
        live = deepcopy(self.report)
        for game in live['games']: game['terminal'] = tuple(game['terminal'])
        self.assertEqual(self.check_report(live, self.request), self.check_report(self.report, self.request))

    def test_private_history_corruption(self):
        for field, value in [('privateHistorySha256', 'incorrect'), ('ply', 999), ('value', float('nan'))]:
            report = deepcopy(self.report); report['games'][0]['learnerDecisions'][0][field] = value
            with self.assertRaises(AssertionError): self.check_report(report, self.request)

    def test_opponent_or_terminal_corruption(self):
        for fault in ('reward', 'label', 'opponent-digest', 'learner-digest', 'opponent-trainable', 'result'):
            report = deepcopy(self.report)
            if fault == 'reward': report['games'][0]['learnerPoints'] = .25
            elif fault == 'label': report['games'][0]['opponent'] = 'unallocated'
            elif fault == 'opponent-digest': report['opponentDigests']['current'] = 'changed'
            elif fault == 'learner-digest': report['behaviorDigest'] = 'changed'
            elif fault == 'opponent-trainable': report['opponentEpisodesTrainable'] = True
            else: report['games'][0]['terminal'] = ['1/2-1/2', 'invented draw']
            with self.assertRaises(AssertionError): self.check_report(report, self.request)

    def test_duplicate_missing_or_extra_episode(self):
        for fault in ('duplicate', 'missing', 'extra'):
            report = deepcopy(self.report); request = deepcopy(self.request)
            if fault == 'duplicate': request[1]['seed'] = request[0]['seed']
            elif fault == 'missing': report['games'].pop()
            else: report['games'][0]['learnerDecisions'].append(deepcopy(report['games'][0]['learnerDecisions'][0]))
            with self.assertRaises(AssertionError): self.check_report(report, request)


if __name__ == '__main__': unittest.main()
