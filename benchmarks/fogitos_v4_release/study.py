"""Repair-only release validation; frozen payloads stay immutable."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks')]
from benchmarks.compute_slot import compute_slot
from benchmarks.fogitos_v4_release.export import export,digest
from benchmarks.run_depth_eval import verify_files
from benchmarks.sketch5_parallel import hardware_gate,run_logged,save
from benchmarks.host_admission import HostAdmission
from benchmarks.misty_submission.bootstrap_checks import branch_checks


def unpack(archive,dest):
    dest.mkdir()
    with zipfile.ZipFile(archive) as z:
        for item in z.infolist():
            p=dest/item.filename
            assert p.resolve().is_relative_to(dest.resolve())
            p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(z.read(item))
            p.chmod((item.external_attr>>16)&0o777)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text());out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
    state=dict(status='waiting',attempts=[],strengthEvidence=False)
    def record(**kw):
        state.update(kw,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',state)
    try:
        with compute_slot(plan['id']) as fd:
            verify_files(plan);save(out/'protocol.json',plan);save(out/'hardware.json',hardware_gate())
            parent=ROOT/plan['parentArchive'];assert digest(parent.read_bytes())==plan['parentSha256']
            summary=export(parent,out/'fogitos-v4.zip');save(out/'export.json',summary)
            unpack(out/'fogitos-v4.zip',out/'relocated');unpack(parent,out/'previous')
            manifest=json.loads((ROOT/plan['manifest']).read_text());python=manifest['python']
            admission=HostAdmission(plan['hostAdmission'],[126,127,254,255],out/'host-admission')
            def run(label,cmd,timeout,timed=False):
                if timed:
                    record(status='waiting for host readiness',pending=label,active=None)
                    admission.wait(label)
                record(status='running',pending=None,active=label)
                attempt=dict(id=label,status='running');state['attempts'].append(attempt)
                result=run_logged(cmd,out/label,0,timeout=timeout,slot_fd=fd)
                attempt.update(result,status='passed' if result['returncode']==0 else 'failed');record(active=None)
                assert result['returncode']==0,label
                assert result['peakProcessTreeRssBytes']<3*1024**3
                verify_files(plan)
            root=out/'relocated'
            run('regression',['env','PYTHONPATH='+str(ROOT)+':'+str(root/'runtime/site-packages'),python,
                 ROOT/'benchmarks/fogitos_v4_release/checks.py','--root',root,
                 '--source',root/'correctness/source/src','--native',root/'correctness/native',
                 '--stockfish',root/'runtime/stockfish','--output',out/'regression/result.json'],180)
            assert json.loads((out/'regression/result.json').read_text())['passed']
            branches=branch_checks();assert len(branches)==12;save(out/'bootstrap.json',branches)
            parity=[]
            for i,seed in enumerate(plan['seeds']):
                rows={}
                for arm in ['previous','relocated']:
                    package=out/arm;label=f'parity-{seed}-{arm}'
                    run(label,[python,'-I','-S','-B',ROOT/'benchmarks/fogitos_v3_release/probe.py',
                        '--root',package,'--site',package/'runtime/site-packages',
                        '--build',package/'correctness','--stockfish',package/'runtime/stockfish',
                        '--case',ROOT/plan['cases'][i],'--correctness-plan',package/'correctness-plan.json',
                        '--seed',seed,'--output',out/label/'result.json','--package'],180)
                    rows[arm]=json.loads((out/label/'result.json').read_text());assert rows[arm]['passed']
                for field in ('fingerprint','flags','nativeSha256','solverSha256'):
                    assert rows['previous'][field]==rows['relocated'][field],field
                parity.append(dict(seed=seed,matched=True));save(out/'parity.json',parity)
            games=[]
            for color in ('black','white'):
                label='deployment-'+color
                run(label,[python,ROOT/'benchmarks/fogitos_v4_release/smoke.py','--plan',a.plan.resolve(),
                           '--color',color,'--output',out/label/'game'],3000,timed=True)
                result=json.loads((out/label/'game/result.json').read_text());assert result['passed'];games.append(result)
            assert digest(parent.read_bytes())==plan['parentSha256']
            save(out/'gate.json',dict(passed=True,export=summary,parity=parity,bootstrapCases=12,
                 deploymentGames=games,nativeRebuilt=False,strengthEvidence=False,arenaValidated=False,uploaded=False))
            record(status='completed; Linux repair package verified')
    except BaseException as exc:
        record(status='failed; preserve evidence',error=repr(exc));raise


if __name__=='__main__':main()
