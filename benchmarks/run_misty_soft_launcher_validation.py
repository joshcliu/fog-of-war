"""Validate the real shared match entry point; four truncated diagnostic games."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate, run_logged, save, sha
from benchmarks.misty_soft_selection.commands import FLAGS
from benchmarks.misty_soft_selection.guard_contract import audit_row


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    a = p.parse_args(); plan = json.loads(a.plan.read_text())
    assert plan['status'] == 'registered' and not plan['strengthGamesAuthorized']
    out = ROOT / plan['output']; out.mkdir(parents=True, exist_ok=False)
    state = dict(status='waiting', cases=[], strengthEvidence=False)
    def checkpoint(**kw):
        state.update(kw, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out / 'progress.json', state)
    checkpoint()
    try:
        with compute_slot(plan['id']) as slot:
            verify_files(plan)
            mp = ROOT / plan['baselineManifest']; m = json.loads(mp.read_text()); verify_files(m)
            assert list(FLAGS) == plan['flags']
            assert sha(mp) == plan['baselineManifestSha256']
            save(out / 'protocol.json', plan); save(out / 'hardware.json', hardware_gate())
            for i, case in enumerate(plan['cases']):
                folder = out / f'case-{i}'; checkpoint(status='actual match launcher', active=i)
                result = run_logged([m['python'], ROOT / 'benchmarks/misty_soft_selection/match_v2.py',
                    '--manifest', mp, '--seed', case['seed'], '--color', case['color'],
                    '--base', case['base'], '--increment', case['increment'], '--max-plies', 4,
                    '--output', folder / 'game'], folder, 0, timeout=90, slot_fd=slot)
                assert result['returncode'] == 0, 'Soft launcher validation failed; no retry'
                g = json.loads((folder / 'game/summary.json').read_text())['games'][0]
                audit = json.loads((folder / 'game/audit.json').read_text())
                commands = json.loads((folder / 'game/commands.json').read_text())
                expected = [m['python'], str(ROOT / 'benchmarks/misty_soft_selection/adapter.py'),
                    *plan['flags'], '--source', m['source'], '--seed', str(case['seed']), '--stockfish', m['stockfish'],
                    '--metrics', str(folder / 'game' / f"{case['seed']}-{case['color']}-metrics.jsonl")]
                assert commands[0 if case['color']=='white' else 1] == expected
                assert g['plies'] == 4 and not g['failure'] and len(g['metrics']) == 2
                for row in g['metrics']:
                    assert row['softNeighborhood'] and row['source'] != 'emergency'
                    audit_row(row)
                assert not any(audit[k] for k in ('candidateForfeits', 'opponentForfeits',
                    'clockAnomalies', 'overshoots', 'memoryViolations', 'missingMetrics', 'guardContractFailures'))
                state['cases'].append(dict(**case, candidateDecisions=2, passed=True,
                    diagnosticOnly=True, limitation='Four-ply truncation; no strength score'))
                checkpoint()
            verify_files(plan); verify_files(m)
            save(out / 'gate.json', dict(passed=True, actualMatchLaunches=4, candidateDecisions=8,
                strengthEvidence=False, strengthGamesAuthorized=False))
            checkpoint(status='complete; independent review required', active=None)
    except BaseException as error:
        checkpoint(status='stopped; review required', error=repr(error)); raise


if __name__ == '__main__':
    main()
