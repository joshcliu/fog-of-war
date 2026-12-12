"""Bounded isolated native phase timing; never launches a strength screen."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate,run_logged,save,sha


def signals(path):
    rows=[json.loads(s) for s in path.read_text().splitlines()]
    matches=[]
    for r in rows:
        assert 'nativeTiming' in r, 'missing native counters'
        for name in r.get('timing',{}):
            if not name.startswith(('belief.native.','search.native.','native.')):continue
            timing=r.get('timing',{}).get(name,{})
            if timing.get('maxWall',0)>=.1:
                matches.append(dict(ply=r['ply'],name=name,python=timing,native=r['nativeTiming']))
        if any(m.get('maxNs',0)>=100_000_000 for m in r['nativeTiming']['meters'].values()) and not any(m['ply']==r['ply'] for m in matches):
            matches.append(dict(ply=r['ply'],name='native body or allocation',native=r['nativeTiming']))
    return matches


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text());out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
    progress=dict(status='waiting',games=[],privateReplays=[],strengthEvidence=False)
    def checkpoint(**kw):
        progress.update(kw,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
    checkpoint()
    try:
        with compute_slot(plan['id']) as fd:
            verify_files(plan);baseline=json.loads((ROOT/plan['baselineManifest']).read_text());verify_files(baseline)
            save(out/'protocol.json',plan);save(out/'hardware.json',hardware_gate())
            save(out/'provenance.json',dict(protocolSha256=sha(a.plan)))
            def execute(cmd,folder,timeout):
                return run_logged(cmd,out/folder,0,timeout=timeout,slot_fd=fd)
            checkpoint(status='isolated build')
            build=ROOT/plan['buildDirectory']
            r=execute([sys.executable,ROOT/'benchmarks/misty_native_timing_v3/build.py',build],'build',1200)
            if r['returncode']:raise RuntimeError('Build failed; no replays')
            manifest_path=build/'manifest.json';m=json.loads(manifest_path.read_text());verify_files(m)
            save(out/'installation-manifest.json',m)
            checkpoint(status='instrumentation parity checks')
            r=execute([m['python'],ROOT/'benchmarks/misty_native_timing_v3/preflight.py','--plan',a.plan,
                       '--manifest',manifest_path,'--output',out/'preflight'],'preflight-process',600)
            if r['returncode']:raise RuntimeError('Instrumentation integrity failed; no replays')
            checkpoint(preflight=json.loads((out/'preflight/gate.json').read_text()))
            for i,case in enumerate(plan['cases']):
                verify_files(plan);verify_files(m);hardware_gate()
                name=Path(case).stem;checkpoint(status='private replay',activeCase=name)
                r=execute([m['python'],ROOT/'benchmarks/misty_native_timing_v3/trace.py',
                    '--case',ROOT/case,'--seed',plan['replaySeed']+i,'--stockfish',m['stockfish'],
                    '--output',out/name],name+'-process',plan['perCaseTimeout'])
                if r['returncode']:raise RuntimeError('Private replay failed; no retry')
                summary=json.loads((out/name/'summary.json').read_text())
                if summary['maxVAS']>=6*1024**3:raise RuntimeError('Replay memory gate')
                progress['privateReplays'].append(summary)
                found=signals(out/name/'decisions.jsonl');checkpoint(activeCase=None)
                if found:
                    save(out/'captured.json',found);checkpoint(status='complete; native call delay captured; review before changes');return
            for seed in range(plan['seedPairs'][0],plan['seedPairs'][1]+1):
                for color in ('black','white'):
                    verify_files(plan);verify_files(m);hardware_gate()
                    name=f'{seed}-{color}';folder=f'matches/{name}';checkpoint(status='live diagnostic',activeGame=name)
                    r=execute([m['python'],ROOT/'benchmarks/misty_native_timing_v3/match.py','--manifest',manifest_path,
                        '--seed',seed,'--color',color,'--base',plan['base'],'--increment',plan['increment'],
                        '--max-plies',plan['maxPlies'],'--output',out/folder/'game'],folder,plan['maxGameSeconds'])
                    game=out/folder/'game';g=json.loads((game/'summary.json').read_text())['games'][0]
                    audit=json.loads((game/'audit.json').read_text());progress['games'].append(dict(seed=seed,color=color,
                        score=g['score'],failure=g['failure'],plies=g['plies'],audit=audit));checkpoint(activeGame=None)
                    if r['returncode']:raise RuntimeError('Live diagnostic integrity failure; no retry')
                    found=signals(game/(name+'-trace.jsonl'))
                    if found:
                        save(out/'captured.json',found);checkpoint(status='complete; native call delay captured; review before changes');return
            checkpoint(status='complete; no monitored native body/allocation/call over100ms; no extension authorized')
    except BaseException as error:
        checkpoint(status='stopped; review required',error=repr(error));raise

if __name__=='__main__':main()
