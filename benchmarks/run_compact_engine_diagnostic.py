"""Bounded diagnosis only; never launches games or alters frozen candidate v2."""
import json
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'benchmarks'))
from compute_slot import compute_slot
from sketch5_parallel import run_logged, save, sha, hardware_gate

out = ROOT/'results/sketch5-compact-engine-diagnostic-2026-10-28'
plan_path = ROOT/'benchmarks/plans/sketch5-compact-engine-diagnostic-2026-10-28.json'
plan = json.loads(plan_path.read_text());out.mkdir(exist_ok=False)
with compute_slot('Compact v2 omitted-move development diagnosis') as fd:
    hardware_gate();source = ROOT/plan['source']
    if sha(source) != plan['sourceSha256']:
        raise ValueError('Private source changed')
    frames = json.loads(source.read_text())['frames'];lines = ['0']
    for i, frame in enumerate(frames):
        lines.append('observe '+frame['black'])
        if i%2 and i+1 < len(frames):
            lines.append('move '+frames[i+1]['move'])
    snapshot = ROOT/'results/sketch5-compact-belief-2026-10-28-v2/candidate'
    execution = run_logged(['g++', '-std=c++17', '-O2', '-pthread', '-I', snapshot/'native',
                            ROOT/'benchmarks/compact_belief/engine_diagnostic.cpp', '-o', out/'engine-probe'],
                           out/'build', 0, slot_fd=fd, timeout=180)
    if execution['returncode']:
        raise ValueError('Development probe build failed')
    result = run_logged([out/'engine-probe', snapshot/'reference/assets/stockfish14'],
                        out/'probe', 0, slot_fd=fd, timeout=120, input_text='\n'.join(lines)+'\n')
    save(out/'summary.json', dict(execution=result, protocolSha256=sha(plan_path),
                                strengthEvidence=False, gamesLaunched=False))
