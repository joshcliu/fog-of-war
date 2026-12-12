"""One bounded process-supervision mechanism study; never starts strength games."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate,run_logged,save,sha
from benchmarks.misty_supervised.validate import validate

def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text());out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
    progress=dict(status='waiting',parity=[],replays=[],strengthEvidence=False,gamesAuthorized=False)
    def checkpoint(**kw):
        progress.update(kw,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
    checkpoint()
    try:
        with compute_slot(plan['id']) as fd:
            verify_files(plan);m=json.loads((ROOT/plan['baselineManifest']).read_text());verify_files(m)
            counts=[validate(json.loads((ROOT/f).read_text())) for f in plan['cases']]
            save(out/'protocol.json',plan);save(out/'hardware.json',hardware_gate())
            save(out/'provenance.json',dict(protocolSha256=sha(a.plan),manifestSha256=sha(ROOT/plan['baselineManifest']),
                expectedPrivateDecisions=counts,python=m['python'],stockfish=m['stockfish']))
            def execute(cmd,name,timeout):
                r=run_logged(cmd,out/name,0,timeout=timeout,slot_fd=fd)
                if r['returncode']:raise RuntimeError(name+' failed; preserve and stop')
                if r['peakProcessTreeRssBytes']>=6*1024**3:raise RuntimeError('Memory gate failed')
                return r
            checkpoint(status='native-stall supervision fixtures')
            lib=out/'busy-fixture.so'
            execute(['cc','-shared','-fPIC','-O2',ROOT/'benchmarks/misty_pc_profile/profile.c','-o',lib],'fixture-build',60)
            save(out/'fixture-manifest.json',dict(source=sha(ROOT/'benchmarks/misty_pc_profile/profile.c'),binary=sha(lib)))
            execute([m['python'],ROOT/'benchmarks/misty_supervised/mechanism.py','--library',lib,'--output',out/'mechanism'],
                    'mechanism-process',60)
            for i in range(2):
                seed=plan['paritySeed']+i;results=[]
                for mode in (('frozen','publishing') if i%2==0 else ('publishing','frozen')):
                    checkpoint(status='fixed-work publication parity',active=f'{seed}-{mode}')
                    script='misty_supervised' if mode=='publishing' else 'misty_coalesced_kluss'
                    cmd=[m['python'],ROOT/f'benchmarks/{script}/fixed_probe.py','--case',ROOT/plan['parityCase'],
                         '--seed',seed,'--stockfish',m['stockfish'],'--coalesced-kluss']
                    if mode=='publishing':cmd+=['--publication-output',out/f'publication-{seed}.json']
                    execute(cmd,f'parity/{seed}-{mode}',120)
                    results.append(json.loads((out/f'parity/{seed}-{mode}/stdout.txt').read_text().strip().splitlines()[-1]))
                assert results[0]==results[1],'Publication changed fixed-work decisions/RNG/risk/tree'
                progress['parity'].append(dict(seed=seed,matched=True));checkpoint(active=None)
            for i,case in enumerate(plan['cases']):
                verify_files(plan);verify_files(m);hardware_gate();seed=plan['replaySeed']+i
                checkpoint(status='supervised private-history replay',active=case)
                execute([m['python'],ROOT/'benchmarks/misty_supervised/probe.py','--case',ROOT/case,'--seed',seed,
                    '--stockfish',m['stockfish'],'--output',out/f'private-{i}'],f'private-{i}-process',plan['perCaseTimeout'])
                summary=json.loads((out/f'private-{i}/summary.json').read_text())
                progress['replays'].append(dict(case=case,seed=seed,**summary));checkpoint()
                assert summary['decisions']==counts[i] and summary['emergencies']==0,'Private replay gate failed'
            verify_files(plan);verify_files(m)
            save(out/'gate.json',dict(passed=True,mechanism=True,parityPairs=len(progress['parity']),
                privateDecisions=sum(r['decisions'] for r in progress['replays']),strengthEvidence=False,gamesAuthorized=False))
            checkpoint(status='complete; mechanism passed; fresh safety protocol needed',active=None)
    except BaseException as e:
        checkpoint(status='stopped; review required',error=repr(e));raise

if __name__=='__main__':main()
