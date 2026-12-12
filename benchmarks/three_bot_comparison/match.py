"""Frozen whole-bot comparison. The parent runner must hold compute_slot.

Ordinary, referee-confirmed move timeouts are scored outcomes in this descriptive
cohort. Other failures stop for review. No bot behavior or clocks are patched.
"""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from referee import run_match
from run_depth_eval import audit_pair


def command_for(name, spec, seed, metrics, installation):
    if name == 'misty':
        return [installation['python'], str(ROOT/'benchmarks/misty_bridge/adapter.py'),
                '--seed', str(seed), '--stockfish', installation['stockfish'],
                '--metrics', str(metrics)]
    return [str(ROOT/spec['root']/'reference/assets/obscuro'), *spec['flags'],
            '--seed', str(seed), '--metrics', str(metrics)]


def outcome_status(replay):
    """A time loss is not a broken stopwatch; other failures need diagnosis."""
    if replay['result'] == '*':
        return 'infrastructure-error'
    if not replay.get('failedSide'):
        return 'normal'
    reports = replay.get('studentReports', [])
    if (replay['reason'].startswith('Time forfeit') and len(reports) == 1
            and reports[0]['code'] == 'time_limit'
            and reports[0]['side'] == replay['failedSide']
            and reports[0]['phase'] == 'move'):
        return 'scored-time-forfeit'
    return 'review-required'


def audit_completeness(replay, side_metrics):
    errors = []
    plies = len(replay['frames']) - 1
    for color, metrics in side_metrics.items():
        accepted = (plies + (color == 'white')) // 2
        # A killed timed-out decision may have no final telemetry, or one final
        # metric whose move never became a frame. Accepted moves must all exist.
        extra = int(replay.get('failedSide') == color)
        if not accepted <= len(metrics) <= accepted + extra:
            errors.append(f'{color}: {len(metrics)} metrics for {accepted} accepted moves')
        for metric in metrics:
            if metric.get('auxRecoveryIntegrityErrors', 0):
                errors.append(f'{color}: auxiliary integrity error')
            if metric.get('auxRecoveryCommitted') and not metric.get('auxCurrentEndpoint'):
                errors.append(f'{color}: auxiliary transfer was not a completed current endpoint')
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--pairing', required=True)
    parser.add_argument('--stage', choices=['smoke', 'screen'], required=True)
    parser.add_argument('--seed', type=int, required=True)
    parser.add_argument('--color', choices=['white', 'black'], required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    pair = next(p for p in plan['pairings'] if p['id'] == args.pairing)
    spec = plan[args.stage]
    install = json.loads((ROOT/plan['mistyInstallationManifest']).read_text())
    out = args.output.resolve(); out.mkdir(parents=True, exist_ok=False)
    stem = f'{args.seed}-{args.color}'
    files = [out/(stem+'-metrics.jsonl'), out/(stem+'-opponent-metrics.jsonl')]
    ids = [pair['candidate'], pair['opponent']]
    commands = [command_for(name, plan['bots'][name], args.seed+i*1_000_000,
                            files[i], install) for i, name in enumerate(ids)]
    names = [plan['bots'][name]['label'] for name in ids]
    ordered = commands if args.color == 'white' else commands[::-1]
    labels = names if args.color == 'white' else names[::-1]
    (out/'commands.json').write_text(json.dumps(ordered, indent=2)+'\n')
    start = time.monotonic()
    replay = run_match(*ordered, base=spec['baseSeconds'], increment=spec['incrementSeconds'],
                       max_plies=spec['maxPlies'], white_name=labels[0], black_name=labels[1])
    (out/(stem+'.json')).write_text(json.dumps(replay, indent=2)+'\n')
    metrics = [[json.loads(s) for s in f.read_text().splitlines()] if f.exists() else [] for f in files]
    result = replay['result']
    score = None if result == '*' else (.5 if result == '1/2-1/2'
             else float(result == ('1-0' if args.color == 'white' else '0-1')))
    game = dict(pairing=pair['id'], candidate=ids[0], opponent=ids[1], seed=args.seed,
                color=args.color, score=score, result=result, reason=replay['reason'],
                failure=replay.get('failedSide'), outcomeStatus=outcome_status(replay),
                plies=len(replay['frames'])-1, seconds=time.monotonic()-start,
                metrics=metrics[0], replay=stem+'.json')
    (out/'summary.json').write_text(json.dumps({'games': [game]}, indent=2)+'\n')
    audit = {'clockAnomalies': [], 'integrityErrors': []}
    try:
        audit = audit_pair(out, spec['incrementSeconds'], 1)
        other = 'black' if args.color == 'white' else 'white'
        audit['integrityErrors'] = audit_completeness(replay, dict(zip((args.color, other), metrics)))
    except Exception as error:
        audit['integrityErrors'] = [repr(error)]
    audit['outcomeStatus'] = game['outcomeStatus']
    (out/'audit.json').write_text(json.dumps(audit, indent=2)+'\n')
    print(json.dumps({k: v for k, v in game.items() if k != 'metrics'}), flush=True)
    if (audit['clockAnomalies'] or audit['integrityErrors']
            or game['outcomeStatus'] not in ('normal', 'scored-time-forfeit')
            or (args.stage == 'smoke' and game['failure'])):
        raise SystemExit('Comparison stopped for integrity, infrastructure, or unexpected failure')


if __name__ == '__main__':
    main()
