import copy
import json
from pathlib import Path
import tempfile
import unittest

from benchmarks.selfplay_foundation.review_training_stage import dispatch_identity
from benchmarks.selfplay_foundation.league_stages import sha


class DispatchCorrectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.plan=self.root/'plan.json';self.plan.write_text('{}')
        self.stage=dict(id='original',command=['python','study.py','--run-id','fourth'])
        self.old=self.root/'results/remote-jobs/original';self.old.mkdir(parents=True)
        self.new=self.root/'results/remote-jobs/corrected';self.new.mkdir()
        self.status=dict(jobs=[dict(id='original',status='failed',exitCode=1,processPresent=False,completedAt='2026-11-11T01:00:00'),
                              dict(id='corrected',startedAt='2026-11-11T01:02:00')])
        (self.old/'request.json').write_text(json.dumps(dict(managedLock=True,command=self.stage['command'])))
        (self.old/'state.json').write_text(json.dumps(self.status['jobs'][0]))
        (self.old/'run.log').write_text('Traceback\nRuntimeError: Missing parent lock\n')
        (self.new/'request.json').write_text(json.dumps(dict(managedLock=False,gpuPilot=False)))
        self.record=dict(passed=True,planSha256=sha(self.plan),runId='fourth',originalJobId='original',
                         correctedJobId='corrected',correctedCommand=self.stage['command'],
                         checkedAt='2026-11-11T01:01:00',failedLaunchHashes={str(p.relative_to(self.root)):sha(p) for p in self.old.iterdir()})
        for k in ('stageWasCreated','trainingGames','optimizerUpdates','seedsConsumed','sourcesChanged',
                  'modelChanged','protocolChanged','correctedManagedLock'):self.record[k]=False

    def call(self,record=None,status=None):
        p=self.root/'correction.json';p.write_text(json.dumps(record or self.record))
        return dispatch_identity(self.root,self.plan,'fourth',self.stage,status or self.status,p)

    def test_valid_and_default(self):
        self.assertEqual(self.call(),'corrected')
        self.assertEqual(dispatch_identity(self.root,self.plan,'fourth',self.stage,self.status),'original')

    def test_no_training_or_source_changes(self):
        for k in ('stageWasCreated','trainingGames','optimizerUpdates','seedsConsumed','sourcesChanged',
                  'modelChanged','protocolChanged','correctedManagedLock'):
            with self.subTest(k=k):
                r=copy.deepcopy(self.record);r[k]=1
                with self.assertRaises(ValueError):self.call(r)

    def test_identity_command_and_time(self):
        for key,value in [('planSha256','wrong'),('runId','wrong'),('originalJobId','wrong'),
                          ('correctedJobId','original'),('correctedCommand',['different']),
                          ('checkedAt','2026-11-11T01:03:00')]:
            with self.subTest(key=key):
                r=copy.deepcopy(self.record);r[key]=value
                with self.assertRaises(ValueError):self.call(r)

    def test_evidence_and_parent_locks(self):
        r=copy.deepcopy(self.record);r['failedLaunchHashes']={}
        with self.assertRaises(ValueError):self.call(r)
        (self.new/'request.json').write_text(json.dumps(dict(managedLock=True,gpuPilot=False)))
        with self.assertRaises(ValueError):self.call()

    def test_original_must_be_terminal_failure(self):
        for key,value in [('status','running'),('exitCode',0),('processPresent',True)]:
            s=copy.deepcopy(self.status);s['jobs'][0][key]=value
            with self.assertRaises(ValueError):self.call(status=s)


if __name__=='__main__':unittest.main()
