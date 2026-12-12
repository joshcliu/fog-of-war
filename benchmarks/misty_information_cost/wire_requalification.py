"""Fresh ordinary-history safety after EP, containment and telemetry repairs.

Reuse the original game and independent price audits. The only wire-command
change is the explicit v3 telemetry adapter, pinned in the new protocol.
"""
import argparse
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_information_cost import wire_v2 as original

original_commands = original.commands


def read(path):
    return json.loads(Path(path).read_text())


def commands(plan, spec, out, plan_path):
    ordered = original_commands(plan, spec, out, plan_path)
    for command in ordered:
        assert command[1] == str(ROOT/'benchmarks/misty_information_cost/local_wire_v2.py')
        command[1] = str(ROOT/'benchmarks/misty_information_cost/local_wire_v3.py')
    return ordered


def contracts(plan):
    # configure now installs the EP rule, so its actual frozen source must be
    # importable in this regression process as it is in both bot launchers.
    sys.path[:0] = [str(ROOT/plan['native']), str(ROOT/plan['parentSource']/'src')]
    import os
    import chess
    from fow_chess.rules import ChessRules
    from benchmarks.misty_information_cost.local_wire_v2 import (
        configured_environment, expected_flags, current_flags)
    from benchmarks.misty_deadline_contract.adapter import configure
    for enabled in (False, True):
        os.environ.update(expected_flags(enabled))
        configure(Path('/diagnostic/unused-stockfish'))
        assert all(v is None for v in current_flags().values())
        assert configured_environment(configure, Path('/diagnostic/unused-stockfish'), enabled) == expected_flags(enabled)
    ep = chess.Board('k3r3/8/8/3pP3/8/8/8/4K3 w - d6 0 1')
    assert ChessRules().root_fen(ep).split()[3] == 'd6'
    return dict(passed=True, resetReproduced=True, flagsRestoredAfterReset=True,
                fogLegalEpPreserved=True, engineProcesses=0)


def ledger(job):
    """Keep completed scores and every failed attempt visible even on a stop."""
    closed = []
    for folder in job.out.iterdir():
        summary = folder/'summary.json'
        if folder.is_dir() and summary.exists():
            closed.append(read(summary))
    closed.sort(key=lambda row: (row['stage'], row['seed'], row['color']))
    save(job.out/'closed-games.json', closed)
    safety = [row for row in closed if row['stage'] != 'startup']
    failed = [a['id'] for a in job.state['attempts'] if a['status'] == 'failed']
    job.record(completedGames=len(safety), diagnosticPoints=sum(r['score'] or 0. for r in safety),
               forfeits=sum(bool(r['failure']) for r in safety), failedAttempts=failed)


def review(plan):
    from benchmarks.misty_information_cost import wire_review_v2
    # The reviewer recomputes all original price/referee/value/clock checks and
    # ten corruption rejections. There are no archived-hash substitutions here.
    with patch.object(wire_review_v2, 'commands', commands):
        result = wire_review_v2.review(plan)
    result['currentSourceRuntimeQualified'] = result['safetyGatePassed']
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--stage', choices=('contracts', 'startup', 'safety'))
    parser.add_argument('--index', type=int)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--review', action='store_true')
    args = parser.parse_args(); plan = read(args.plan)
    if args.review:
        save(args.output/'audit.json', review(plan)); return
    if args.stage == 'contracts':
        save(args.output/'result.json', contracts(plan)); return
    if args.index is not None:
        spec = plan['startupGames' if args.stage == 'startup' else 'games'][args.index]
        with patch.object(original, 'commands', commands):
            result = original.wire(plan, spec, args.output, args.plan)
        save(args.output/'result.json', result); return
    if 'wireProtocol' in plan:
        with locked_job(args.plan) as job:
            folder = job.run('review', [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(),
                                        '--review', '--output', job.out/'review'], 180)
            result = read(folder/'audit.json'); assert result['passed']
            save(job.out/'audit.json', result)
            job.record(auditPassed=True, safetyGatePassed=result['safetyGatePassed'])
        return
    assert plan['status'] == 'registered'
    with locked_job(args.plan) as job:
        assert read(ROOT/plan['mechanismProgress'])['status'] == 'completed'
        assert read(ROOT/plan['mechanismGate'])['passed']
        assert read(ROOT/plan['historicalAudit'])['safetyGatePassed']
        job.run('configuration-contracts', [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(),
                '--stage', 'contracts', '--output', job.out/'configuration-contracts'], 30)
        results = []; startup = []
        for stage, specs in (('startup', plan['startupGames']), ('safety', plan['games'])):
            for index, spec in enumerate(specs):
                label = f"{spec['stage']}-{spec['seed']}-{spec['color']}"; folder = job.out/label
                job.record(activeGame=spec)
                try:
                    job.run(label, [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(),
                        '--stage', stage, '--index', index, '--output', folder], spec['wallSeconds'])
                finally:
                    ledger(job)
                result = read(folder/'result.json'); assert result['passed']
                if stage == 'startup':
                    assert result['appliedDecisions'] > 0
                    startup.append(dict(spec=spec, result=result))
                else:
                    results.append(dict(spec=spec, result=result))
                job.record(activeGame=None)
                print(json.dumps(result['summary']), flush=True)
            if stage == 'startup':
                save(job.out/'startup-gate.json', dict(passed=True, actualFlagsVerified=True,
                     games=startup, strengthEvidence=False))
        result = original.gate(results)
        result.update(protocolSha256=sha(args.plan), sourcePins=len(plan['hashes']),
            next='Independent full audit of this repaired runtime before any separate strength protocol.')
        save(job.out/'gate.json', result)
        job.record(safetyGatePassed=result['passed'])


if __name__ == '__main__':
    main()
