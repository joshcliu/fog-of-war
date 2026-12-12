"""Isolated native risk implementation, oracle and fixed-work parity only."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate,run_logged,save,sha


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text());out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
    status=dict(status='waiting',startedAt=datetime.now(timezone.utc).isoformat(),strengthEvidence=False,gamesLaunched=0)
    def checkpoint(**fields):
        status.update(fields,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',status)
    checkpoint()
    try:
        with compute_slot(plan['id']) as slot:
            verify_files(plan);base=json.loads((ROOT/plan['baselineManifest']).read_text());verify_files(base)
            broad=json.loads((ROOT/plan['broadGate']).read_text());assert broad['passed']
            save(out/'protocol.json',plan);save(out/'hardware.json',hardware_gate())
            save(out/'provenance.json',dict(protocolSha256=sha(a.plan),baselineSha256=sha(ROOT/plan['baselineManifest'])))
            checkpoint(status='isolated build')
            result=run_logged([sys.executable,ROOT/'benchmarks/misty_king_risk/build.py',ROOT/plan['buildDirectory']],
                out/'build',0,timeout=1200,slot_fd=slot)
            if result['returncode']:raise RuntimeError('Build failed; no tests or games')
            manifest=json.loads((ROOT/plan['buildDirectory']/'manifest.json').read_text());verify_files(manifest)
            save(out/'installation-manifest.json',manifest)
            checkpoint(status='native oracle, cancellation and cost checks')
            result=run_logged([manifest['python'],ROOT/'benchmarks/misty_king_risk/preflight.py',
                '--plan',a.plan,'--output',out/'checks'],out/'preflight',0,timeout=180,slot_fd=slot)
            if result['returncode']:raise RuntimeError('Native diagnostic failed; preserve')
            gate=json.loads((out/'checks/gate.json').read_text());checkpoint(nativeGate=gate)
            if not gate['passed']:
                checkpoint(status='complete; native cost gate failed; no games');return
            checkpoint(status='unchanged playing-path parity')
            parity=[]
            for seed in range(plan['diagnosticSeed'],plan['diagnosticSeed']+2):
                outputs=[]
                for name,m in [('frozen',base),('with-native-api',manifest)]:
                    folder=out/f'parity-{seed}-{name}'
                    result=run_logged([m['python'],ROOT/'benchmarks/misty_uci/multiroot_probe.py','--bounded',
                        '--case',ROOT/plan['parityCase'],'--seed',seed,'--stockfish',m['stockfish']],
                        folder,0,timeout=120,slot_fd=slot)
                    if result['returncode']:raise RuntimeError('Fixed-work probe failed')
                    outputs.append(json.loads((folder/'stdout.txt').read_text().strip().splitlines()[-1]))
                assert outputs[0]==outputs[1], 'Native API changed fixed-work play'
                parity.append(dict(seed=seed,matched=True,roots=outputs[0]['roots'],iterations=outputs[0]['iterations']))
            verify_files(plan);verify_files(base);verify_files(manifest)
            checkpoint(status='complete; native mechanism passed; no playing candidate or games',parity=parity)
    except BaseException as exc:
        checkpoint(status='stopped; review required',error=repr(exc));raise


if __name__=='__main__':main()
