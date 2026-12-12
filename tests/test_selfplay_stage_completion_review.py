"""Fault injection for passive stage-completion evidence; no neural computation."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest

from benchmarks.selfplay_foundation.league_stages import sha
from benchmarks.selfplay_foundation.review_training_stage import review


class CompletionReviewContracts(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name);self.now=datetime.now(timezone.utc)
        self.plan_path=self.root/'plan.json';self.audit_path=self.root/'audit.json';self.status_path=self.root/'status.json'
        self.output=self.root/'results/cohort';self.stage_dir=self.output/'stages/train-first'
        self.monitor=self.root/'benchmarks/selfplay_foundation/monitor_league.py'
        self.monitor.parent.mkdir(parents=True);self.monitor.write_text('synthetic trusted auditor identity')
        self.plan=dict(status='registered',output='results/cohort',hashes={},
            resources=dict(cpuAffinity=[126,127,254,255],addressSpaceGiB=8),runtime=dict(freezeSha256=''),
            training=dict(targetLearnerDecisions=100,gamesPerBatch=64,snapshotDecisions=[100]),
            runs=[dict(id=name,family='seed1',arm=name,warmStart=dict(sha256='warm',stateDigest='d0')) for name in ('first','second')],
            stages=[dict(id='job-'+name,stage='train',runId=name,command=['python','fixture.py','--run-id',name]) for name in ('first','second')])
        self.stage_dir.mkdir(parents=True);(self.stage_dir/'environment.txt').write_text('frozen fixture environment')
        self.plan['runtime']['freezeSha256']=sha(self.stage_dir/'environment.txt');self.write(self.plan_path,self.plan)
        self.write(self.output/'protocol.json',self.plan);self.write(self.stage_dir/'contracts.json',dict(returncode=0))
        run=self.output/'first';run.mkdir();self.final=run/'final.pt';self.final.write_bytes(b'fixture final checkpoint')
        self.checkpoint=run/'checkpoint-000000101.pt';self.checkpoint.write_bytes(b'fixture scheduled checkpoint')
        checkpoint=dict(path=str(self.checkpoint.relative_to(self.root)),sha256=sha(self.checkpoint),stateDigest='d1',decisions=101,updates=1,crossedDecisionThresholds=[100])
        self.row=dict(id='first',family='seed1',arm='first',targetReached=True,decisions=101,updates=1,games=64,warmStartSha256='warm',
            final=dict(path=str(self.final.relative_to(self.root)),sha256=sha(self.final),stateDigest='d1',decisions=101,updates=1),checkpoints=[checkpoint])
        self.write(run/'summary.json',self.row)
        self.write(self.stage_dir/'gate.json',dict(passed=True,stage='train',planSha256=sha(self.plan_path),row=self.row))
        self.evidence=run/'batch-00001'/'collection.json';self.write(self.evidence,dict(fixture=True))
        self.audit=dict(passed=True,planSha256=sha(self.plan_path),auditorSha256=sha(self.monitor),
            runs=[dict(id='first',updates=1,games=64,decisions=101,batches=[dict(index=1,beforeDigest='d0',afterDigest='d1',decisions=101,
                evidenceHashes={str(self.evidence.relative_to(self.root)):sha(self.evidence)})])])
        self.write(self.audit_path,self.audit)
        self.status=dict(checkedAt=self.now.isoformat(),jobs=[dict(id='job-first',status='completed',exitCode=0,processPresent=False,
            host='sketch5.csail.mit.edu',cpuAffinity=[126,127,254,255],addressSpaceLimitGiB=8,command=['env','PIN=1',*self.plan['stages'][0]['command']])])
        self.write(self.status_path,self.status)

    def write(self,path,data):
        path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(data,indent=2)+'\n')

    def run_review(self):
        return review(self.root,self.plan_path,'first',self.audit_path,self.status_path,self.now)

    def test_valid_terminal_stage_is_only_conditionally_eligible(self):
        result=self.run_review();self.assertTrue(result['passed'])
        self.assertEqual(result['nextStageSubjectToFreshAdmission'],'job-second')
        self.assertFalse(result['strengthEvidence']);self.assertEqual(result['policyCalls'],0)

    def test_live_or_failed_process_rejected(self):
        for update in (dict(processPresent=True),dict(exitCode=1),dict(status='running')):
            original=dict(self.status['jobs'][0]);self.status['jobs'][0].update(update);self.write(self.status_path,self.status)
            with self.assertRaises(ValueError):self.run_review()
            self.status['jobs'][0]=original

    def test_stale_status_or_wrong_command_rejected(self):
        self.status['checkedAt']=(self.now-timedelta(seconds=301)).isoformat();self.write(self.status_path,self.status)
        with self.assertRaises(ValueError):self.run_review()
        self.status['checkedAt']=self.now.isoformat();self.status['jobs'][0]['command'].append('different-job');self.write(self.status_path,self.status)
        with self.assertRaises(ValueError):self.run_review()

    def test_incomplete_private_audit_rejected(self):
        self.audit['runs'][0]['decisions']=100;self.write(self.audit_path,self.audit)
        with self.assertRaises(ValueError):self.run_review()

    def test_changed_evidence_and_checkpoint_rejected(self):
        original=self.evidence.read_bytes();self.evidence.write_bytes(b'changed')
        with self.assertRaises(ValueError):self.run_review()
        self.evidence.write_bytes(original);self.checkpoint.write_bytes(b'changed')
        with self.assertRaises(ValueError):self.run_review()

    def test_broken_model_digest_chain_rejected(self):
        self.audit['runs'][0]['batches'][0]['afterDigest']='wrong';self.write(self.audit_path,self.audit)
        with self.assertRaises(ValueError):self.run_review()

    def test_failed_cohort_cannot_advance_from_an_earlier_good_stage(self):
        self.write(self.output/'gate.json',dict(passed=False))
        with self.assertRaises(ValueError):self.run_review()


if __name__=='__main__':unittest.main()
