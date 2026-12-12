"""Prevent an incomplete or stale safety cohort from qualifying for games."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from benchmarks.misty_issue_combination.register_cohort import (
    GROWTH, TACTICAL, SAFETY_REPORTS, qualification, sha,
)


class QualificationTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        helper = self.root/'benchmarks/misty_tactical_refresh/private_safety_review.py'
        helper.parent.mkdir(parents=True)
        helper.write_text('# frozen private review\n')
        self.private_helper = helper
        for job, arms in [(GROWTH, ['a']), (TACTICAL, ['b', 'ab'])]:
            out = self.root/'results'/job
            out.mkdir(parents=True)
            evidence = out/'replay.json'
            evidence.write_text('{}\n')
            hashes = {str(evidence.relative_to(self.root)): sha(evidence)}
            games = [dict(stage=stage, seed=seed, color=color, score=.5,
                          reason='Draw', plies=20, failure=None,
                          **({'arm': arm} if job == TACTICAL else {}))
                     for arm in arms for stage in ('smoke', 'screen')
                     for seed in (100, 101) for color in ('white', 'black')]
            self.save(out/'progress.json', dict(partial=False, games=games))
            self.save(out/'gate.json', dict(safetyGatePassed=True, games=games,
                                           eligibleArms=arms))
            self.save(out/SAFETY_REPORTS[job], dict(
                passed=True, games=games, candidateForfeits=0,
                opponentForfeits=0, evidenceHashes=hashes))
            self.save(self.root/'benchmarks/plans'/(job+'.json'), dict(
                hashes={str(helper.relative_to(self.root)): sha(helper)}))
            if job == TACTICAL:
                self.save(out/'private-review-complete.json', dict(
                    closedGames=16, partial=False, engineCalls=0,
                    analysisSourceSha256=sha(helper), evidenceHashes=hashes))

    @staticmethod
    def save(path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value))

    def test_current_report_names_and_complete_cohort(self):
        _, _, reviews, paths, private = qualification(self.root)
        self.assertEqual([len(reviews[j]['games']) for j in (GROWTH, TACTICAL)], [8, 16])
        self.assertEqual(paths[TACTICAL].name, 'terminal-review-v3.json')
        self.assertEqual(private.name, 'private-review-complete.json')

    def test_incomplete_or_contaminated_evidence_rejected(self):
        out = self.root/'results'/TACTICAL
        mutations = [
            ('progress.json', lambda x: x.update(partial=True)),
            ('gate.json', lambda x: x.update(safetyGatePassed=False)),
            ('gate.json', lambda x: x.update(eligibleArms=['b'])),
            ('gate.json', lambda x: x['games'][0].update(score=1.)),
            ('terminal-review-v3.json', lambda x: x.update(passed=False)),
            ('terminal-review-v3.json', lambda x: x.update(opponentForfeits=1)),
            ('terminal-review-v3.json', lambda x: x['games'].__setitem__(1, x['games'][0])),
            ('terminal-review-v3.json', lambda x: x['games'][0].update(plies=22)),
            ('private-review-complete.json', lambda x: x.update(closedGames=15)),
            ('private-review-complete.json', lambda x: x.update(engineCalls=1)),
            ('private-review-complete.json', lambda x: x.update(evidenceHashes={})),
        ]
        for name, mutate in mutations:
            with self.subTest(name=name, mutation=mutate):
                path = out/name; original = json.loads(path.read_text())
                changed = deepcopy(original); mutate(changed); self.save(path, changed)
                try:
                    with self.assertRaises(AssertionError): qualification(self.root)
                finally: self.save(path, original)

    def test_changed_replay_is_rejected(self):
        (self.root/'results'/GROWTH/'replay.json').write_text('{"changed":true}')
        with self.assertRaises(AssertionError): qualification(self.root)

    def test_changed_source_is_rejected(self):
        self.private_helper.write_text('# changed\n')
        with self.assertRaises(AssertionError): qualification(self.root)

    def test_stale_report_name_is_not_substituted(self):
        out = self.root/'results'/TACTICAL
        (out/'terminal-review-v3.json').rename(out/'closed-inspection.json')
        with self.assertRaises(FileNotFoundError): qualification(self.root)


if __name__ == '__main__':
    unittest.main()
