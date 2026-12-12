"""Fresh Linux validation of shield/captor emergency arms; no match dispatch."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate,run_logged,save,sha
from benchmarks.host_admission import HostAdmission
from benchmarks.misty_belief_rules_audit.locate import completed_absent
from benchmarks.misty_resilience.job_contract import terminal_absent


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text())
    assert plan['status']=='registered' and not plan['gamesAuthorized'] and not plan['shadowEligible']
    out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
    progress=dict(status='waiting',attempts=[],strengthGames=0)
    def record(**kw):
        progress.update(kw,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
    record()
    try:
        with compute_slot(plan['id']) as slot:
            for job in plan['afterJobs']:completed_absent(job)
            for expected in plan.get('priorTerminalJobs',[]):terminal_absent(ROOT,expected)
            manifest=json.loads((ROOT/plan['manifest']).read_text())
            identities=[json.loads((ROOT/f).read_text()) for f in plan['frozenIdentities']]
            def verify():
                verify_files(plan);verify_files(manifest)
                for identity in identities:verify_files(dict(expectedFilesSha256=identity['candidateFiles']))
            verify();save(out/'protocol.json',plan);save(out/'hardware.json',hardware_gate())
            admission=HostAdmission(plan['hostAdmission'],plan['resources']['cpuAffinity'],out/'host-admission')
            end=time.monotonic()+plan['wallSeconds'];results={}
            for attempt in plan['attempts']:
                record(status='waiting for host readiness',active=None)
                admission.wait(attempt['id'])
                verify();assert time.monotonic()<end
                args=[manifest['stockfish'] if v=='@STOCKFISH' else v for v in attempt['args']]
                entry=dict(id=attempt['id'],status='running');progress['attempts'].append(entry)
                record(status='running',active=attempt['id'])
                folder=out/attempt['id']
                execution=run_logged([manifest['python'],ROOT/'benchmarks/misty_thp/launch.py',
                    '--mode','off','--',manifest['python'],ROOT/attempt['script'],*args],folder,0,
                    timeout=min(attempt['timeoutSeconds'],end-time.monotonic()),slot_fd=slot)
                entry.update(status='completed' if execution['returncode']==0 else 'failed',**execution)
                record(active=None)
                assert execution['returncode']==0 and execution['peakProcessTreeRssBytes']<6*1024**3
                result=json.loads((folder/'stdout.txt').read_text().splitlines()[-1]);assert result['passed']
                if 'decision' in result:
                    assert result['decision']['virtualBytes']<6*1024**3
                results[attempt['id']]=result
            assert results['parent']['fingerprint']==results['shield']['fingerprint']==results['off']['fingerprint']==results['on']['fingerprint']
            verify();gate=dict(passed=True,processes=len(results),defaultOffParity=True,healthySearchParity=True,
                shadowEligible=False,protocolSha256=sha(a.plan),gamesAuthorized=False,strengthEvidence=False)
            save(out/'gate.json',gate);record(status='completed; safety and strength protocol required',gate=gate)
    except BaseException as exc:
        record(status='stopped; review required',error=repr(exc));raise


if __name__=='__main__':main()
