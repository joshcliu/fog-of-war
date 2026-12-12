"""One game, preserving every terminal outcome. Caller must own compute_slot."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter'), str(ROOT/'benchmarks')]
from referee import run_match
from run_depth_eval import audit_pair


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--misty-python', type=Path, required=True)
    p.add_argument('--stockfish', type=Path, required=True)
    p.add_argument('--incumbent', type=Path, required=True)
    p.add_argument('--seed', type=int, required=True)
    p.add_argument('--color', choices=['white','black'], required=True)
    p.add_argument('--max-plies', type=int, default=1000)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    out = args.output.resolve(); out.mkdir(parents=True, exist_ok=False)
    stem = f'{args.seed}-{args.color}'
    candidate_metrics = out/(stem+'-metrics.jsonl')
    other_metrics = out/(stem+'-opponent-metrics.jsonl')
    # Preserve the virtualenv interpreter symlink: resolve() would bypass its env.
    candidate = [str(args.misty_python.absolute()), str(Path(__file__).with_name('adapter.py')),
                 '--seed', str(args.seed), '--stockfish', str(args.stockfish.resolve()),
                 '--metrics', str(candidate_metrics)]
    other = [str(args.incumbent.resolve()), '--mode','research','--seconds','1',
             '--worlds','256','--capacity','1000000','--retained-worlds','4096',
             '--recovery-checkpoints','0','--seed',str(args.seed+1_000_000),
             '--metrics',str(other_metrics)]
    commands = [candidate, other] if args.color == 'white' else [other, candidate]
    names = ['Misty v1.6', 'Frozen Adaptive'] if args.color == 'white' else ['Frozen Adaptive', 'Misty v1.6']
    (out/'commands.json').write_text(json.dumps(commands, indent=2)+'\n')
    start = time.monotonic()
    replay = run_match(*commands, base=180, increment=2, max_plies=args.max_plies,
                       white_name=names[0], black_name=names[1])
    replay_path = out/(stem+'.json')
    replay_path.write_text(json.dumps(replay,indent=2)+'\n')
    def rows(path):
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
    result = replay['result']
    score = .5 if result == '1/2-1/2' else float(result == ('1-0' if args.color == 'white' else '0-1'))
    game = dict(seed=args.seed,color=args.color,score=score,result=result,reason=replay['reason'],
                failure=replay.get('failedSide'),plies=len(replay['frames'])-1,
                seconds=time.monotonic()-start,metrics=rows(candidate_metrics),replay=replay_path.name)
    (out/'summary.json').write_text(json.dumps({'games':[game]},indent=2)+'\n')
    audit = audit_pair(out, 2, 1)
    # The shared clock audit aligns available metrics; require completeness too.
    if not game['failure'] and result != '*':
        for color, metrics in [(args.color,game['metrics']),
                               ('black' if args.color=='white' else 'white',rows(other_metrics))]:
            n = (game['plies'] + (color=='white')) // 2
            if len(metrics) != n:
                raise ValueError('Missing decision telemetry: '+color)
    (out/'audit.json').write_text(json.dumps(audit,indent=2)+'\n')
    print(json.dumps({k:v for k,v in game.items() if k!='metrics'}),flush=True)
    if game['failure'] or result == '*' or audit['clockAnomalies']:
        raise SystemExit('Game failed integrity/clock/protocol gate; preserve result')


if __name__=='__main__':
    main()
