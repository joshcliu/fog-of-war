"""One capacity hypothesis, all saved private cases, no automatic game admission."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_reachability.local import locked_job, save, sha


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    overlay = json.loads((ROOT/plan['overlayManifest']).read_text())
    def verify_overlay():
        for path, digest in overlay['hashes'].items():
            assert sha(path) == digest, path
    with locked_job(args.plan) as job:
        verify_overlay()
        probe = [job.runtime['pythonPath'], ROOT/'benchmarks/misty_tree_capacity/probe.py', '--plan', args.plan.resolve()]
        folder = job.run('export', [*probe, '--mode', 'export', '--output', job.out/'export'], 30)
        export = json.loads((folder/'result.json').read_text())
        assert export['passed']
        def run(label, case, arm, seed, fixed=None):
            verify_overlay()
            feature = job.out/'export'/(case['id']+'.json')
            assert sha(feature) == case['sha256']
            output = job.run(label, [*probe, '--mode', 'decision', '--feature', feature,
                '--arm', arm, '--seed', seed, *(['--fixed', fixed] if fixed is not None else []),
                '--output', job.out/label], 45)
            verify_overlay()
            result = json.loads((output/'result.json').read_text())
            assert result['passed'] and result['before']['inputSha256'] == case['sha256']
            return result
        for i, index in enumerate(plan['parityIndices']):
            case = export['cases'][index]
            rows = [run(f'parity-{i}-{arm}', case, arm, plan['paritySeeds'][i], 8) for arm in ['parent', 'off']]
            assert rows[0]['before'] == rows[1]['before']
            assert rows[0]['fingerprint'] == rows[1]['fingerprint']
        groups = []
        arms = ['parent', 'deep8', 'deep32']
        for i, case in enumerate(export['cases']):
            rows = {}
            # Rotate order to avoid always warming the host for the large arm.
            for arm in arms[i % 3:] + arms[:i % 3]:
                rows[arm] = run(f"case-{i:02}-{arm}", case, arm, plan['decisionSeedStart']+i)
            for row in rows.values():
                assert row['before'] == rows['parent']['before']
                assert row['fingerprint']['roots'] == rows['parent']['fingerprint']['roots']
            groups.append(dict(case=case, arms={arm:dict(seconds=row['seconds'], source=row['source'],
                nodes=row['fingerprint']['treeNodes'], iterations=row['fingerprint']['iterations'],
                move=row['fingerprint']['move'], observed=row['observed'], error=row['error'],
                guardIncomplete=row['guardIncomplete'], frozen=any(c['frozen'] for c in row['checkpoints']))
                for arm,row in rows.items()}))
            save(job.out/'comparisons.json', dict(groups=groups, partial=len(groups)<28, strengthEvidence=False))
            print(json.dumps(dict(completed=len(groups), case=case['id'], arms=groups[-1]['arms'])), flush=True)
        saturated = [g for g in groups if g['arms']['deep8']['frozen']]
        ratios = [g['arms']['deep32']['nodes']/g['arms']['deep8']['nodes'] for g in saturated]
        checks = dict(all28=len(groups)==28,
            largeTreeActivated=sum(g['arms']['deep32']['nodes']>8192 for g in groups)>=7,
            saturatedControls=len(saturated)>=4,
            doubledMedianTree=bool(ratios) and median(ratios)>=2.)
        save(job.out/'gate.json', dict(passed=all(checks.values()), checks=checks,
            largerThan8192=sum(g['arms']['deep32']['nodes']>8192 for g in groups),
            saturatedControls=len(saturated), medianNodeRatio=median(ratios) if ratios else None,
            processes=len(job.state['attempts']), sourcePins=len(plan['hashes']),
            completedAt=datetime.now(timezone.utc).isoformat(), gamesAuthorized=False,
            strengthEvidence=False, linuxValidated=False))


if __name__ == '__main__':
    main()
