"""Export the frozen combined candidate, then exact parity and deployment checks."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks')]
from benchmarks.compute_slot import compute_slot
from benchmarks.run_depth_eval import verify_files
from benchmarks.sketch5_parallel import hardware_gate,run_logged,save
from benchmarks.host_admission import HostAdmission
from benchmarks.misty_submission.bootstrap_checks import branch_checks,flags
from benchmarks.fogitos_v3_release.export_v2 import export,read,sha


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=read(a.plan);assert plan['status']=='registered' and sys.platform=='linux'
    out=ROOT/plan['output'];out.mkdir(exist_ok=False,parents=True)
    state=dict(status='waiting for compute',attempts=[],pairs=[],uploaded=False,strengthEvidence=False)
    def record(**kw):
        state.update(kw,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',state)
    record()
    try:
        with compute_slot(plan['id']) as slot:
            verify_files(plan);save(out/'protocol.json',plan);save(out/'hardware.json',hardware_gate())
            previous=read(ROOT/'results/remote-jobs'/plan['sourceJob']/'state.json')
            assert previous['status']=='failed' and previous['exitCode']==1
            proc=Path('/proc')/str(previous['pid'])/'cmdline'
            assert not proc.exists() or plan['sourceJob'].encode() not in proc.read_bytes()
            assert read(ROOT/plan['sourcePreflight'])['passed']
            assert flags(ROOT/plan['launcherDirectory']/'launch.py')==plan['flags']
            branches=branch_checks();assert len(branches)==12
            save(out/'bootstrap-checks.json',dict(passed=True,cases=branches))
            record(status='exporting exact frozen build')
            summary=export(ROOT,plan,out)
            manifest=read(ROOT/plan['manifest']);python=manifest['python']
            admission=HostAdmission(plan['hostAdmission'],plan['resources']['cpuAffinity'],out/'host-admission')
            def run(label,command,timeout):
                verify_files(plan);record(status='waiting for host readiness',active=None,pending=label)
                admission.wait(label)
                attempt=dict(id=label,status='running');state['attempts'].append(attempt)
                record(status='running',active=label,pending=None)
                execution=run_logged(command,out/label,0,timeout=timeout,slot_fd=slot)
                attempt.update(execution,status='completed' if execution['returncode']==0 else 'failed');record(active=None)
                assert execution['returncode']==0,label
                assert execution['peakProcessTreeRssBytes']<3*1024**3
                verify_files(plan)
            for i,seed in enumerate(plan['seeds']):
                results={}
                for arm in (('source','package') if i%2==0 else ('package','source')):
                    packaged=arm=='package';root=out/'relocated' if packaged else ROOT
                    build=root/'correctness' if packaged else ROOT/plan['combinedBuild']
                    label=f'parity-{seed}-{arm}'
                    command=[python,'-I','-S','-B',ROOT/plan['probe'],
                        '--root',root,'--site',root/'runtime/site-packages' if packaged else ROOT/plan['site'],
                        '--build',build,'--stockfish',root/'runtime/stockfish' if packaged else ROOT/manifest['stockfish'],
                        '--case',ROOT/plan['cases'][i],'--correctness-plan',ROOT/plan['sourcePlan'],
                        '--seed',seed,'--output',out/label/'result.json']
                    if packaged:command.append('--package')
                    run(label,command,180);results[arm]=read(out/label/'result.json');assert results[arm]['passed']
                for field in ('fingerprint','flags','nativeSha256','solverSha256'):
                    assert results['source'][field]==results['package'][field],field
                state['pairs'].append(dict(seed=seed,matched=True));record()
            games=[]
            for color in ('black','white'):
                label='deployment-'+color
                run(label,[python,ROOT/plan['smoke'],'--plan',a.plan.resolve(),
                    '--color',color,'--output',out/label/'game'],3000)
                result=read(out/label/'game/result.json');assert result['passed'];games.append(result)
            assert sha(out/'fogitos-v3.zip')==summary['zipSha256']
            verify_files(dict(expectedFilesSha256=read(ROOT/plan['combinedManifest'])['hashes']))
            save(out/'gate.json',dict(passed=True,zipSha256=summary['zipSha256'],
                parity=state['pairs'],bootstrapCases=12,deploymentGames=games,
                nativeDeploymentPassed=True,arenaValidated=False,uploaded=False,activated=False,
                strengthEvidence=False,screenComplete=False,defaultChanged=False))
            record(status='completed; package and Linux deployment verified; arena validation pending')
    except BaseException as error:
        record(status='failed; preserve evidence',error=repr(error),active=None);raise


if __name__=='__main__':main()
