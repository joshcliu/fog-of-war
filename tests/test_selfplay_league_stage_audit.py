"""Stage integrity contracts using temporary metadata; no policies or games."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from benchmarks.selfplay_foundation.league_stages import begin_stage, sha


class StageAuditContracts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name); self.path = self.root / 'plan.json'
        self.plan = dict(status='registered', output='results/cohort',
            training=dict(targetLearnerDecisions=100, gamesPerBatch=64),
            runs=[dict(id=i, family='seed1', arm=i, warmStart=dict(sha256='warm')) for i in ('current', 'league')])
        self.write(self.path, self.plan)

    def write(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True); path.write_text(json.dumps(value, indent=2) + '\n')

    def start(self, stage='train', run='current'):
        return begin_stage(self.root, self.path, stage, run)

    def finish(self, run='current'):
        output, folder, _, _ = self.start(run=run)
        final = output / run / 'final.pt'; final.parent.mkdir(); final.write_bytes(b'fixture-weights')
        spec = next(r for r in self.plan['runs'] if r['id'] == run)
        row = dict(id=run, family=spec['family'], arm=spec['arm'], targetReached=True,
            decisions=101, updates=1, games=64, warmStartSha256='warm',
            final=dict(path=str(final.relative_to(self.root)), sha256=sha(final), decisions=101, updates=1))
        self.write(output / run / 'summary.json', row)
        self.write(folder / 'gate.json', dict(passed=True, stage='train', planSha256=sha(self.path), row=row))
        return output, folder, row

    def test_ordered_runs_and_final_evaluation(self):
        self.finish(); self.finish('league')
        _, folder, completed, selected = self.start('evaluate', None)
        self.assertEqual(folder.name, 'evaluate'); self.assertEqual(len(completed), 2); self.assertEqual(selected, [])

    def test_interrupted_or_completed_stage_cannot_be_rerun(self):
        output, folder, _, _ = self.start()
        self.write(folder / 'sentinel.json', {'keep': True})
        with self.assertRaises(ValueError): self.start()
        self.assertEqual(json.loads((folder / 'sentinel.json').read_text()), {'keep': True})

    def test_later_stage_cannot_start_early(self):
        for stage, run in [('train', 'league'), ('evaluate', None)]:
            with self.assertRaises(ValueError): self.start(stage, run)

    def test_terminal_cohort_cannot_continue(self):
        output, _, _ = self.finish()
        for passed in (True, False):
            self.write(output / 'gate.json', {'passed': passed})
            with self.assertRaises(ValueError): self.start(run='league')

    def test_changed_protocol_or_checkpoint_rejected(self):
        output, _, row = self.finish()
        changed = deepcopy(self.plan); changed['training']['targetLearnerDecisions'] = 99
        self.write(self.path, changed)
        with self.assertRaises(ValueError): self.start(run='league')
        self.write(self.path, self.plan)
        (self.root / row['final']['path']).write_bytes(b'changed')
        with self.assertRaises(ValueError): self.start(run='league')

    def test_incomplete_budget_rejected(self):
        output, folder, row = self.finish(); row['decisions'] = 99
        self.write(output / 'current' / 'summary.json', row)
        self.write(folder / 'gate.json', dict(passed=True, stage='train', planSha256=sha(self.path), row=row))
        with self.assertRaises(ValueError): self.start(run='league')


if __name__ == '__main__': unittest.main()
