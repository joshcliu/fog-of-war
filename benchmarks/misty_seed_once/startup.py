"""Exercise the actual adapter chain and referee before full safety games."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def save(path, data):
    with path.open('x') as stream:
        json.dump(data, stream, indent=2)
        stream.write('\n')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    args.output.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((ROOT / plan['manifest']).read_text())
    results = []
    for arm in plan['arms']:
        for enabled in (False, True):
            for color in ('white', 'black'):
                seed = plan['startupSeed'] + len(results)
                name = f'{arm}-{"on" if enabled else "off"}-{color}'
                folder = args.output / name
                candidate = dict(plan['candidate'])
                candidate['flags'] = list(candidate['flags'])
                if enabled:
                    candidate['flags'] += ['--seed-once', '--correctness-plan',
                                           str(args.plan.resolve()), '--correctness-arm', arm]
                child = dict(plan, opponents=['parent'], bots=dict(candidate=candidate, parent=plan['parent']),
                             smoke=dict(plan['screen'], maxPlies=2))
                child_path = args.output / (name + '-plan.json')
                save(child_path, child)
                command = [manifest['python'], str(ROOT/'benchmarks/misty_seed_once/match.py'),
                           '--plan', str(child_path), '--opponent', 'parent', '--stage', 'smoke',
                           '--seed', str(seed), '--color', color, '--output', str(folder)]
                save(args.output / (name+'-command.json'), command)
                with (args.output/(name+'-stdout.txt')).open('x') as stdout, \
                     (args.output/(name+'-stderr.txt')).open('x') as stderr:
                    proc = subprocess.run(command, cwd=ROOT, stdout=stdout, stderr=stderr,
                                          timeout=plan['startupCaseSeconds'])
                assert proc.returncode == 0, name
                audit = json.loads((folder/'audit.json').read_text())
                game = json.loads((folder/'summary.json').read_text())['games'][0]
                assert audit['passed'] and game['failure'] is None and game['plies'] == 2
                assert len(audit['idleContracts']) == 2
                assert all(r['decisions'] == 1 for r in audit['idleContracts'])
                results.append(dict(case=name, seed=seed, color=color, enabled=enabled,
                                    arm=arm, passed=True, plies=2, strengthEvidence=False))
                save(args.output/(name+'-result.json'), results[-1])
    assert len(results) == 8
    save(args.output/'result.json', dict(passed=True, cases=results, strengthEvidence=False))


if __name__ == '__main__':
    main()
