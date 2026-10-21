"""Paired subprocess games: paper reconstruction versus the frozen heuristic.

Uses the unmodified official referee. All failures are scored and retained.
Agents receive protocol observations, never the referee's hidden board.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from referee import run_match
from benchmarks.simulate import bootstrap_pairs


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def model_assets(extra_arguments):
    """Record the actual coefficients passed to the native model loader."""
    assets = {}
    for i, argument in enumerate(extra_arguments):
        if argument == '--fog-model':
            if i+1 == len(extra_arguments):
                raise ValueError('Missing --fog-model path')
            path = Path(extra_arguments[i+1]).resolve()
            assets[str(path)] = sha(path)
    return assets


def model_asset_errors(config):
    errors = []
    for assets in config.get('modelAssetsSha256', {}).values():
        for path, digest in assets.items():
            if not Path(path).is_file() or sha(Path(path)) != digest:
                errors.append('Model changed during the match: '+path)
    return errors


def summary(records):
    metrics=[m for r in records for m in r['metrics']]
    scores=[r['score'] for r in records]
    def mean(field):
        return sum(m.get(field,0) for m in metrics)/max(1,len(metrics))
    return {'games':len(records),'wins':scores.count(1.),'draws':scores.count(.5),
            'losses':scores.count(0.),'score':sum(scores)/max(1,len(scores)),
            'pairedBootstrap95':bootstrap_pairs(records),
            'failures':sum(r['failure'] is not None for r in records),
            'meanSearchSeconds':mean('searchSeconds'),'meanBeliefSeconds':mean('beliefSeconds'),
            'maxPositions':max((m['positions'] for m in metrics),default=0),
            'meanInfosets':mean('infosets'),'meanExpansions':mean('expansions'),
            'meanCarriedWorlds':mean('carriedWorlds'),'meanOffPathWorlds':mean('offPathWorlds'),
            'mixedMoveFraction':sum(m['mixedActions']>1 for m in metrics)/max(1,len(metrics))}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pairs',type=int,default=5)
    parser.add_argument('--seed',type=int,default=3001)
    parser.add_argument('--seconds',type=float,default=5.)
    parser.add_argument('--worlds',type=int,default=256)
    parser.add_argument('--opponent-worlds',type=int,
                        help='Independent root target for reference/research opponents')
    parser.add_argument('--capacity',type=int,default=1_000_000)
    parser.add_argument('--retained-worlds',type=int,default=4096)
    parser.add_argument('--recovery-checkpoints',type=int,choices=[0,1,2],default=0)
    parser.add_argument('--candidate',choices=['reference','research'],default='reference')
    parser.add_argument('--colors', choices=['both','white','black'], default='both')
    parser.add_argument('--implementation',choices=['cpp','python'],default='cpp')
    parser.add_argument('--opponent-implementation',choices=['cpp','python'],default='cpp')
    parser.add_argument('--opponent',choices=['belief','capture','reference','research'],default='belief')
    parser.add_argument('--baseline-root',type=Path,help='Frozen checkout for the heuristic comparator')
    parser.add_argument('--candidate-root',type=Path,help='Frozen source/binary snapshot for the candidate')
    parser.add_argument('--candidate-arg',action='append',default=[],
                        help='Extra candidate argument; use --candidate-arg=--flag')
    parser.add_argument('--opponent-arg',action='append',default=[])
    parser.add_argument('--base-time',type=float,default=180.)
    parser.add_argument('--increment',type=float,default=2.)
    parser.add_argument('--max-plies',type=int,default=1000)
    parser.add_argument('--rounds',type=int)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if min(args.pairs,args.seconds,args.worlds,args.capacity,args.retained_worlds,args.max_plies,args.base_time)<=0 or args.increment<0:
        parser.error('budgets and counts must be positive, increment nonnegative')
    if args.opponent_worlds is not None and args.opponent_worlds < 1:
        parser.error('opponent-worlds must be positive')
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    output=(args.output or ROOT/'results'/f'{stamp}-reference-vs-{args.opponent}').resolve()
    output.mkdir(parents=True,exist_ok=False)
    candidate_root = (args.candidate_root or ROOT).resolve()
    sources={str(p.relative_to(candidate_root)):sha(p) for folder in ('agent','reference','research','benchmarks')
             for p in (candidate_root/folder).glob('*.py')}
    sources.update({str(p.relative_to(candidate_root)):sha(p) for p in (candidate_root/'native').glob('*')
                    if p.suffix in ('.cpp','.hpp')})
    comparator_root = args.baseline_root or ROOT
    comparator_sources = {str(p.relative_to(comparator_root)): sha(p)
                          for folder in ('agent','reference','research')
                          for p in (comparator_root/folder).glob('*.py')}
    comparator_sources.update({str(p.relative_to(comparator_root)):sha(p)
                               for p in (comparator_root/'native').glob('*')
                               if p.suffix in ('.cpp','.hpp')})
    config={**vars(args),'baseline_root':str(args.baseline_root) if args.baseline_root else None,
            'candidate_root':str(candidate_root),
            'output':str(output),'sourceSha256':sources,
            'opponentSourceSha256':comparator_sources,
            'engineSha256':sha(candidate_root/'reference/assets/stockfish14'),
            'nativeSha256':sha(candidate_root/'reference/assets/libfogbelief.so'),
            'cppSha256':sha(candidate_root/'reference/assets/obscuro') if args.implementation=='cpp' else None,
            'opponentCppSha256':sha(comparator_root/'reference/assets/obscuro')
                if args.opponent in ('reference','research') and args.opponent_implementation=='cpp' else None,
            'refereeSha256':sha(ROOT/'vendor/mit-starter/referee.py'),
            'harnessSourceSha256':{str(p.relative_to(ROOT)):sha(p) for p in
                                  (Path(__file__).resolve(),ROOT/'benchmarks/simulate.py')},
            'python':sys.version,'platform':platform.platform(),
            'commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
            'dirty':bool(subprocess.check_output(['git','status','--porcelain'],cwd=ROOT,text=True).strip()),
            'harness':'Unmodified MIT subprocess referee, real clocks; no arena resource sandbox',
            'referenceStatus':'Independent paper reconstruction; see docs/obscuro-fidelity.md'}
    config['modelAssetsSha256'] = {'candidate': model_assets(args.candidate_arg),
                                  'opponent': model_assets(args.opponent_arg)}
    records=[]
    (output/'config.json').write_text(json.dumps(config,indent=2)+'\n')
    for seed in range(args.seed,args.seed+args.pairs):
        for color in (('white','black') if args.colors == 'both' else (args.colors,)):
            if errors := model_asset_errors(config):
                raise ValueError('; '.join(errors))
            metrics_path=output/f'{seed}-{color}-metrics.jsonl'
            candidate=([str(candidate_root/'reference/assets/obscuro'),'--mode',args.candidate] if args.implementation=='cpp'
                       else [sys.executable,'-u',str(candidate_root/f'{args.candidate}/bot.py')])
            candidate+=['--seed',str(2*seed),
                       '--seconds',str(args.seconds),'--worlds',str(args.worlds),'--capacity',str(args.capacity),
                       '--retained-worlds',str(args.retained_worlds),
                       '--recovery-checkpoints',str(args.recovery_checkpoints),
                       '--metrics',str(metrics_path)]
            if args.rounds:
                candidate+=['--rounds',str(args.rounds),'--serial']
            candidate+=args.candidate_arg
            baseline = args.baseline_root or ROOT
            if args.opponent in ('reference','research'):
                opponent=([str(baseline/'reference/assets/obscuro'),'--mode',args.opponent]
                          if args.opponent_implementation=='cpp' else
                          [sys.executable,'-u',str(baseline/f'{args.opponent}/bot.py')])
                opponent+=['--seconds',str(args.seconds),'--worlds',str(args.opponent_worlds or args.worlds),
                          '--capacity',str(args.capacity),
                          '--metrics',str(output/f'{seed}-{color}-opponent-metrics.jsonl')]
                if args.rounds:
                    opponent+=['--rounds',str(args.rounds),'--serial']
            else:
                opponent=(["env",f"PYTHON={sys.executable}","bash",str(baseline/'run.sh')] if args.opponent=='belief' else
                          [sys.executable,'-u',str(ROOT/'vendor/mit-starter/baseline.py')])
            opponent+=['--seed',str(2*seed+1)]
            opponent+=args.opponent_arg
            white,black=(candidate,opponent) if color=='white' else (opponent,candidate)
            print(f'Starting {seed} {color}',flush=True)
            started=time.perf_counter()
            replay=run_match(white,black,base=args.base_time,increment=args.increment,max_plies=args.max_plies,
                             white_name=args.candidate if color=='white' else args.opponent,
                             black_name=args.candidate if color=='black' else args.opponent)
            filename=f'{seed}-{color}.json'
            (output/filename).write_text(json.dumps(replay,indent=2)+'\n')
            score=.5 if replay['result']=='1/2-1/2' else float(replay['result']==('1-0' if color=='white' else '0-1'))
            metrics=[json.loads(line) for line in metrics_path.read_text().splitlines()] if metrics_path.exists() else []
            record={'seed':seed,'color':color,'score':score,'result':replay['result'],
                    'reason':replay['reason'],'failure':replay.get('failedSide'),
                    'plies':len(replay['frames'])-1,'seconds':time.perf_counter()-started,
                    'metrics':metrics,'replay':filename}
            if errors := model_asset_errors(config):
                record['provenanceErrors'] = errors
            records.append(record)
            (output/'summary.json').write_text(json.dumps({'config':config,'summary':summary(records),'games':records},indent=2)+'\n')
            print(f'{seed} {color}: score={score:g}, {record["reason"]}, {record["plies"]} plies',flush=True)
            if errors:
                raise ValueError('; '.join(errors))
    print(json.dumps(summary(records),indent=2),flush=True)
    print(output,flush=True)
    if any(r['failure'] or r['result']=='*' for r in records):
        raise SystemExit(1)


if __name__=='__main__':
    main()
