"""Unchanged bots/referee; only the declared treatment of bot forfeits changes."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from referee import run_match
from run_depth_eval import audit_pair
from three_bot_comparison.match import command_for, audit_completeness
from three_bot_comparison.continuation_rules import inclusive_outcome


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--pairing', required=True)
    parser.add_argument('--seed', type=int, required=True)
    parser.add_argument('--color', choices=['white', 'black'], required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    pair = next(p for p in plan['pairings'] if p['id'] == args.pairing)
    spec = plan['screen']; out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    install = json.loads((ROOT/plan['mistyInstallationManifest']).read_text())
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
    score = None if result not in ('1-0', '0-1', '1/2-1/2') else (.5 if result == '1/2-1/2'
        else float(result == ('1-0' if args.color == 'white' else '0-1')))
    reports = replay.get('studentReports', [])
    game = dict(pairing=pair['id'], candidate=ids[0], opponent=ids[1], seed=args.seed,
        color=args.color, score=score, result=result, reason=replay['reason'],
        failure=replay.get('failedSide'), outcomeStatus=inclusive_outcome(replay),
        failureCode=reports[0]['code'] if len(reports) == 1 else None,
        plies=len(replay['frames'])-1, seconds=time.monotonic()-start,
        metrics=metrics[0], replay=stem+'.json')
    (out/'summary.json').write_text(json.dumps({'games': [game]}, indent=2)+'\n')
    audit = dict(clockAnomalies=[], integrityErrors=[])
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
            or game['outcomeStatus'] not in ('normal', 'scored-bot-forfeit')):
        raise SystemExit('Invalid comparison evidence; preserve result and stop for review')


if __name__ == '__main__':
    main()
