"""Process-local THP A/B, fixed policy and fresh diagnostic seeds; no games."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate,run_logged,save,sha

def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text());out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
    progress=dict(status='waiting',comparisons=[],parity=[],strengthEvidence=False)
    def checkpoint(**kw):
        progress.update(kw,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
    checkpoint()
    try:
        with compute_slot(plan['id']) as fd:
            verify_files(plan);m=json.loads((ROOT/plan['baselineManifest']).read_text());verify_files(m)
            save(out/'protocol.json',plan);save(out/'hardware.json',hardware_gate())
            save(out/'provenance.json',dict(protocolSha256=sha(a.plan),manifestSha256=sha(ROOT/plan['baselineManifest'])))
            def execute(mode,cmd,folder,timeout):
                return run_logged([m['python'],ROOT/'benchmarks/misty_thp/launch.py','--mode',mode,'--',*cmd],out/folder,0,timeout=timeout,slot_fd=fd)
            # State inheritance in a new exec, then its child, and no leakage to parent.
            check='import subprocess,sys; from benchmarks.misty_thp.launch import state; s=state(); print(s); assert s==int(sys.argv[1]); subprocess.run([sys.executable,"-c","from benchmarks.misty_thp.launch import state; import sys; assert state()==int(sys.argv[1])",str(s)],check=True)'
            for mode in ('default','off'):
                r=execute(mode,[m['python'],'-c',check,str(int(mode=='off'))],'fixture-'+mode,30)
                if r['returncode']:raise RuntimeError('THP exec/child inheritance fixture failed')
            from benchmarks.misty_thp.launch import state
            assert state()==0,'Child memory policy leaked to study parent'
            for i in range(2):
                seed=plan['paritySeed']+i;results=[]
                for mode in (('default','off') if i%2==0 else ('off','default')):
                    checkpoint(status='fixed-work policy parity',active=f'{seed}-{mode}')
                    r=execute(mode,[m['python'],ROOT/'benchmarks/misty_coalesced_kluss/fixed_probe.py',
                        '--case',ROOT/plan['parityCase'],'--seed',str(seed),'--stockfish',m['stockfish'],
                        '--coalesced-kluss'],f'parity/{seed}-{mode}',120)
                    if r['returncode']:raise RuntimeError('Fixed-work parity process failed; preserve and stop')
                    results.append(json.loads((out/f'parity/{seed}-{mode}/stdout.txt').read_text().strip().splitlines()[-1]))
                assert results[0]==results[1],'Memory policy changed fixed-work semantics'
                progress['parity'].append(dict(seed=seed,matched=True));checkpoint()
            for i,case in enumerate(plan['cases']):
                pair={};seed=plan['replaySeed']+i
                for mode in (('default','off') if i%2==0 else ('off','default')):
                    verify_files(plan);verify_files(m);hardware_gate();name=f'{i}-{mode}'
                    checkpoint(status='paired private-history latency replay',active=name)
                    r=execute(mode,[m['python'],ROOT/'benchmarks/misty_thp/replay.py','--case',ROOT/case,
                        '--seed',str(seed),'--stockfish',m['stockfish'],'--mode',mode,'--output',out/name],
                        name+'-process',plan['perCaseTimeout'])
                    if r['returncode']:raise RuntimeError('Unexpected private replay error; preserve and stop')
                    pair[mode]=json.loads((out/name/'summary.json').read_text())
                progress['comparisons'].append(dict(case=case,seed=seed,results=pair));checkpoint(active=None)
            verify_files(plan);verify_files(m)
            checkpoint(status='complete; diagnostic only; review A/B evidence before any candidate or games')
    except BaseException as e:
        checkpoint(status='stopped; review required',error=repr(e));raise

if __name__=='__main__':main()
