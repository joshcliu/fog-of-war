"""Own-process CPU instruction sampling on unchanged frozen V8; no strength run."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate,run_logged,save,sha
from benchmarks.misty_pc_profile.analyze import analyze

def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text());out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
    progress=dict(status='waiting',games=[],strengthEvidence=False)
    def checkpoint(**kw):
        progress.update(kw,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
    checkpoint()
    try:
        with compute_slot(plan['id']) as fd:
            verify_files(plan);m=json.loads((ROOT/plan['baselineManifest']).read_text());verify_files(m)
            save(out/'protocol.json',plan);save(out/'hardware.json',hardware_gate())
            save(out/'provenance.json',dict(protocolSha256=sha(a.plan),baselineManifestSha256=sha(ROOT/plan['baselineManifest'])))
            def execute(cmd,folder,timeout):return run_logged(cmd,out/folder,0,timeout=timeout,slot_fd=fd)
            checkpoint(status='building CPU sampler only; frozen bot unchanged')
            lib=out/'pc-profile.so'
            r=execute(['cc','-shared','-fPIC','-O2','-g','-Wall','-Wextra','-Werror',
                       ROOT/'benchmarks/misty_pc_profile/profile.c','-o',lib],'build',60)
            if r['returncode']:raise RuntimeError('CPU sampler build failed; no games')
            m['profiler']=str(lib);m['expectedFilesSha256'][str(lib)]=sha(lib)
            manifest=out/'installation-manifest.json';save(manifest,m)
            checkpoint(status='sampling fixtures and frozen fixed-work identity')
            r=execute([m['python'],ROOT/'benchmarks/misty_pc_profile/preflight.py','--plan',a.plan,
                       '--manifest',manifest,'--output',out/'preflight'],'preflight-process',600)
            if r['returncode']:raise RuntimeError('Sampling preflight failed; no games')
            checkpoint(preflight=json.loads((out/'preflight/gate.json').read_text()))
            for seed in plan['seedPairs']:
                for color in ('black','white'):
                    verify_files(plan);verify_files(m);hardware_gate()
                    name=f'{seed}-{color}';folder=f'matches/{name}';game=out/folder/'game'
                    checkpoint(status='live CPU-sampled diagnostic',activeGame=name)
                    r=execute([m['python'],ROOT/'benchmarks/misty_pc_profile/match.py','--manifest',manifest,
                        '--seed',seed,'--color',color,'--base',plan['base'],'--increment',plan['increment'],
                        '--max-plies',plan['maxPlies'],'--output',game],folder,plan['maxGameSeconds'])
                    if not (game/'summary.json').exists():raise RuntimeError('Missing game result; no retry')
                    g=json.loads((game/'summary.json').read_text())['games'][0]
                    audit=json.loads((game/'audit.json').read_text())
                    progress['games'].append(dict(seed=seed,color=color,score=g['score'],failure=g['failure'],plies=g['plies'],audit=audit))
                    checkpoint(activeGame=None)
                    if r['returncode']:raise RuntimeError('Diagnostic integrity failure; no retry')
                    captured=analyze(game)
                    verify_files(plan);verify_files(m)
                    if captured:
                        save(out/'captured.json',captured)
                        checkpoint(status='complete; CPU samples captured during overrun; inspect before changes');return
            checkpoint(status='complete; no whole-turn overrun; no extension authorized')
    except BaseException as error:
        checkpoint(status='stopped; review required',error=repr(error));raise

if __name__=='__main__':main()
