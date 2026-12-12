"""Self-locked, bounded development diagnostic; never installs a playing bot."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--mode'); p.add_argument('--index', type=int); p.add_argument('--output', type=Path)
    a = p.parse_args(); plan = json.loads(a.plan.read_text())
    if a.mode:
        try:
            import fow_rust.fow_rust as native
            import fow_chess.rules as rules
            identity = {str(Path(m.__file__).resolve().relative_to(ROOT)): sha(m.__file__) for m in (native, rules)}
            assert all(plan['hashes'][k] == v for k, v in identity.items())
            save(a.output/'identity.json', identity)
            from benchmarks.misty_fog_rules.repair import install_rules
            install_rules()
            from benchmarks.misty_cold_replay.probe_v2 import contracts, probe
            feature = None if a.mode == 'contracts' else json.loads((ROOT/plan['cases'][a.index]).read_text())
            result = contracts(plan) if feature is None else probe(plan, feature)
            save(a.output/'result.json', result)
        except BaseException as error:
            save(a.output/'failure.json', dict(passed=False, error=repr(error))); raise
        return
    assert plan['status'] == 'registered'
    with locked_job(a.plan) as job:
        job.env.update(PYTHONPATH=os.pathsep.join(map(str, [ROOT/plan['native'], ROOT/plan['source']/'src', ROOT, ROOT/'vendor/mit-starter'])))
        python = Path(job.runtime['pythonPath'])
        def stage(label, mode, index=None):
            cmd = [python, __file__, '--plan', a.plan.resolve(), '--mode', mode, '--output', job.out/label]
            if index is not None: cmd += ['--index', str(index)]
            folder = job.run(label, cmd, plan['childSeconds'])
            result = json.loads((folder/'result.json').read_text()); assert result['passed']; return result
        stage('contracts', 'contracts'); rows = []
        for i in range(len(plan['cases'])): rows.append(stage(f'case-{i}', 'private', i))
        useful = [r for r in rows if r['firstWitnessSeconds'] is not None and r['firstWitnessSeconds'] <= plan['firstWitnessGateSeconds']]
        save(job.out/'gate.json', dict(completed=True, integrityPassed=True,
            passed=len(useful) >= plan['minimumUsefulCases'], usefulCases=[r['id'] for r in useful],
            cases=[{k: v for k, v in r.items() if k != 'currentWitnesses'} for r in rows],
            newGames=0, strengthEvidence=False, defaultChanged=False, automaticGameLaunch=False,
            next='Independent review. A development pass permits designing fresh held-out replay validation only, not playing integration.'))


if __name__ == '__main__': main()
