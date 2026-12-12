"""Read-only audit of the sealed startup-wire cohort; never launches bots."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_validation.audit import audit_game
from benchmarks.misty_validation.contracts import command_for


def validate_commands(actual, expected):
    assert actual == expected, 'Wire command differs from registered flags/seed/artifact'
    assert all(command.count('--seed') == 1 for command in actual)


def rejected(call):
    try:
        call()
    except (AssertionError, ValueError, KeyError):
        return
    raise AssertionError('Corrupted evidence accepted')


def audit(plan_path):
    hashes = {}
    def read(path):
        path = Path(path)
        data = path.read_bytes()
        hashes[str(path.relative_to(ROOT))] = hashlib.sha256(data).hexdigest()
        return json.loads(data)

    plan = read(plan_path)
    study = ROOT/plan['output']
    assert read(study/'protocol.json') == plan
    # The worker still updates progress during later stages. Preserve the closed
    # attempt below rather than treating the mutable progress path as frozen.
    progress = json.loads((study/'progress.json').read_text())
    attempt = [x for x in progress['attempts'] if x['id'] == 'startup-wire']
    assert len(attempt) == 1 and attempt[0]['status'] == 'completed' and attempt[0]['returncode'] == 0
    wire = study/'startup-wire'
    gate = read(wire/'result.json')
    assert gate['passed'] and gate['strengthEvidence'] is False
    manifest = read(ROOT/plan['manifest'])
    remote_root = Path(manifest['source']).parents[2]
    assert remote_root/plan['source'] == Path(manifest['source'])
    expected_names = [f'{arm}-{mode}-{color}' for arm in plan['arms']
                      for mode in ('off', 'on') for color in ('white', 'black')]
    assert [row['case'] for row in gate['cases']] == expected_names
    assert sorted(p.name for p in wire.iterdir() if p.is_dir()) == sorted(expected_names)
    reports = []
    for index, (name, case) in enumerate(zip(expected_names, gate['cases'])):
        arm, mode, color = name.split('-')
        seed = plan['startupSeed'] + index
        assert case == dict(case=name, seed=seed, color=color, enabled=mode == 'on',
                            arm=arm, passed=True, plies=2, strengthEvidence=False)
        folder = wire/name
        other = 'black' if color == 'white' else 'white'
        candidate = deepcopy(plan['candidate'])
        if mode == 'on':
            candidate['flags'] += ['--seed-once', '--correctness-plan',
                str(remote_root/plan_path.relative_to(ROOT)), '--correctness-arm', arm]
        remote_folder = remote_root/folder.relative_to(ROOT)
        paths = [folder/f'{seed}-{color}{suffix}'
                 for suffix in ('-metrics.jsonl', '-opponent-metrics.jsonl')]
        expected = [command_for(remote_root, spec, manifest, seed+offset*1000000,
                               remote_folder/path.name)
                    for offset, (spec, path) in enumerate(zip([candidate, plan['parent']], paths))]
        if color == 'black':
            expected.reverse()
        actual = read(folder/'commands.json')
        validate_commands(actual, expected)
        # Prove the audit rejects the exact startup defect and a foreign seed.
        bad = deepcopy(actual)
        bad[0].remove('--seed')
        rejected(lambda: validate_commands(bad, expected))
        bad = deepcopy(actual)
        bad[0][bad[0].index('--seed')+1] = '-1'
        rejected(lambda: validate_commands(bad, expected))
        game = read(folder/'summary.json')['games'][0]
        assert game['seed'] == seed and game['color'] == color and game['opponent'] == 'parent'
        assert not game['failure'] and game['plies'] == 2
        replay = read(folder/game['replay'])
        assert replay['result'] == game['result'] == '1/2-1/2' and game['score'] == .5
        recorded_audit = read(folder/'audit.json')
        assert recorded_audit['passed'] and not recorded_audit['protocolErrors']
        rows = {}
        for side, path in zip([color, other], paths):
            data = path.read_bytes()
            hashes[str(path.relative_to(ROOT))] = hashlib.sha256(data).hexdigest()
            rows[side] = [json.loads(line) for line in data.splitlines()]
            assert len(rows[side]) == 1
        clock = dict(plan['screen'], maxPlies=2)
        report = audit_game(replay, rows, {color: candidate, other: plan['parent']}, clock)
        bad = deepcopy(replay)
        bad['frames'][1]['clocks'][1] += 1
        rejected(lambda: audit_game(bad, rows, {color: candidate, other: plan['parent']}, clock))
        reports.append(dict(case=name, seed=seed, audit=report, acceptedPlies=2))
    assert len(reports) == 8
    source_files = [Path(__file__), ROOT/'benchmarks/misty_validation/audit.py',
        ROOT/'benchmarks/misty_validation/contracts.py', ROOT/'benchmarks/misty_v1_opponents/match.py',
        ROOT/'benchmarks/misty_v1_opponents/decision_contract.py', ROOT/'benchmarks/misty_idle_budget/match.py',
        ROOT/'benchmarks/misty_soft_selection/startup_contract.py', ROOT/'benchmarks/three_bot_comparison/match.py']
    for path in source_files:
        hashes[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return dict(passed=True, checkedAt=datetime.now(timezone.utc).isoformat(), cases=reports,
                games=8, acceptedPlies=16, commandCorruptionsRejected=16, clockCorruptionsRejected=8,
                closedAttemptSnapshot=attempt[0], strengthEvidence=False, sourceAndEvidenceSha256=hashes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    assert not args.output.exists()
    with compute_slot('seed-once closed startup-wire audit'):
        report = audit(args.plan.resolve())
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open('x') as stream:
            json.dump(report, stream, indent=2)
            stream.write('\n')
        print(json.dumps({k: v for k, v in report.items() if k not in ('cases', 'sourceAndEvidenceSha256')}))


if __name__ == '__main__':
    main()
