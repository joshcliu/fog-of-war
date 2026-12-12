"""Bounded private-input replay analysis; never launches matches or changes a bot."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from compute_slot import compute_slot
from sketch5_parallel import save, sha, hardware_gate, run_logged

plan_path = ROOT/'benchmarks/plans/sketch5-compact-forensics-2026-10-28.json'
plan = json.loads(plan_path.read_text())
out = ROOT/plan['output']
out.mkdir(exist_ok=False)
with compute_slot('Compact v3 private-history forensic analysis') as fd:
    hardware_gate()
    snapshot = ROOT/plan['candidate']
    for path, digest in plan['hashes'].items():
        if sha(ROOT/path) != digest:
            raise ValueError('Forensic input changed: '+path)
    execution = run_logged(['g++','-std=c++17','-O2','-pthread','-I',snapshot/'native',
        ROOT/'benchmarks/compact_belief/forensics.cpp','-o',out/'forensics-probe'],
        out/'build',0,slot_fd=fd,timeout=180)
    if execution['returncode']:
        raise ValueError('Probe compilation failed; preserve attempt')
    report = dict(protocolSha256=sha(plan_path), strengthEvidence=False,
                  exactProductionSamples=False, gamesLaunched=False, streams=[])
    for index, case in enumerate(plan['cases']):
        frames = json.loads((ROOT/case['replay']).read_text())['frames']
        color = case['color'];side = color == 'white';lines = [str(int(side))]
        for ply, frame in enumerate(frames[:-1]):
            lines.append('observe '+frame[color])
            if ply in case['plies']:
                lines.append('analyze '+str(86001+index*100+ply))
            if (ply%2 == 0) == side:
                lines.append('move '+frames[ply+1]['move'])
        folder = out/f'stream-{index:02d}'
        result = run_logged([out/'forensics-probe',snapshot/'reference/assets/stockfish14'],
            folder,0,slot_fd=fd,timeout=60,input_text='\n'.join(lines)+'\n')
        if result['returncode']:
            raise ValueError('Private forensic stream failed; no replacement')
        rows = [json.loads(line) for line in (folder/'stdout.txt').read_text().splitlines()]
        if [r['ply'] for r in rows] != case['plies']:
            raise ValueError('Missing/misaligned forensic output')
        report['streams'].append(dict(case=case, execution=result, decisions=len(rows)))
        save(out/'progress.json',report)
    for path,digest in plan['hashes'].items():
        if sha(ROOT/path) != digest: raise ValueError('Forensic source changed')
    report['complete'] = True
    save(out/'summary.json',report)
