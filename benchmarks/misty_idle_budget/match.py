"""One locked idle-budget candidate game with both-side protocol/clock auditing."""
import argparse
import json
import math
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/'benchmarks'),str(ROOT/'vendor/mit-starter')]
from referee import run_match
from run_depth_eval import audit_pair
from benchmarks.misty_v1_opponents.match import audit_protocol, command_for as bounded_command


def command_for(name, plan, manifest, seed, metrics):
    spec = plan['bots'][name]
    if spec['kind'] == 'bounded-misty':
        return bounded_command(name,plan,manifest,seed,metrics)
    assert spec['kind'] == 'native-adaptive'
    return [str(ROOT/spec['binary']),*spec['flags'],'--seed',str(seed),'--metrics',str(metrics)]


def audit_idle(row):
    idle = row['idleBeliefBudget']
    assert isinstance(idle,dict)
    assert idle['searchReserveSeconds'] == 1.
    assert isinstance(idle['extraSlices'],int) and idle['extraSlices'] >= 0
    assert isinstance(idle['initialWorlds'],int) and idle['initialWorlds'] >= 0
    assert math.isfinite(idle['extraSeconds']) and idle['extraSeconds'] >= 0
    assert idle['finalWorlds'] == row['currentWorlds']
    assert idle['finalComplete'] == row['enumerationComplete']
    assert idle['recovered'] == (idle['initialWorlds'] == 0 and row['currentWorlds'] > 0)
    if idle['extraSlices']:
        assert idle['initialWorlds'] == 0 and not idle['initialComplete']
        reserve = min(.15,.10*row['budgetSeconds'])
        assert row['beliefSeconds'] <= row['budgetSeconds']-reserve-1.+.1
        assert idle['extraSeconds'] <= row['beliefSeconds']+.002
    else:
        assert idle['extraSeconds'] == 0 and not idle['recovered']
        assert row['beliefSeconds'] <= min(1.,.30*row['budgetSeconds'])+.1
    return int(idle['extraSlices'] > 0), int(idle['recovered'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--opponent',choices=('parent','incumbent'),required=True)
    parser.add_argument('--stage',choices=('safety-short','safety-normal','screen'),required=True)
    parser.add_argument('--seed',type=int,required=True)
    parser.add_argument('--color',choices=('white','black'),required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    spec = plan[args.stage]
    manifest = json.loads((ROOT/plan['manifest']).read_text())
    out = args.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    stem = f'{args.seed}-{args.color}'
    metrics = [out/(stem+s) for s in ('-metrics.jsonl','-opponent-metrics.jsonl')]
    ids = ['candidate',args.opponent]
    commands = [command_for(n,plan,manifest,args.seed+i*1000000,metrics[i]) for i,n in enumerate(ids)]
    names = [plan['bots'][n]['label'] for n in ids]
    ordered = commands if args.color == 'white' else commands[::-1]
    ordered_names = names if args.color == 'white' else names[::-1]
    (out/'commands.json').write_text(json.dumps(ordered,indent=2)+'\n')
    started = time.monotonic()
    replay = run_match(*ordered,base=spec['base'],increment=spec['increment'],
        max_plies=spec['maxPlies'],white_name=ordered_names[0],black_name=ordered_names[1])
    (out/(stem+'.json')).write_text(json.dumps(replay,indent=2)+'\n')
    rows = [[json.loads(line) for line in p.read_text().splitlines()] if p.exists() else [] for p in metrics]
    result = replay['result']
    score = None if result == '*' else .5 if result == '1/2-1/2' else float(result == ('1-0' if args.color == 'white' else '0-1'))
    game = dict(seed=args.seed,color=args.color,opponent=args.opponent,pairing=args.opponent,
        candidate='candidate',score=score,result=result,reason=replay['reason'],failure=replay.get('failedSide'),
        plies=len(replay['frames'])-1,seconds=time.monotonic()-started,metrics=rows[0],replay=stem+'.json')
    (out/'summary.json').write_text(json.dumps(dict(games=[game]),indent=2)+'\n')
    audit = dict(protocolErrors=[],clockAnomalies=[],candidateForfeits=0,opponentForfeits=0,
                 idleBudgetActivations=0,idleBudgetRecoveries=0)
    sides = [args.color,'black' if args.color == 'white' else 'white']
    try:
        audit.update(audit_pair(out,spec['increment'],1))
        audit['initialization'] = audit_protocol(replay,dict(zip(sides,rows)),
            {s:plan['bots'][n]['kind'] for s,n in zip(sides,ids)},spec)
        for row in rows[0]:
            activated,recovered = audit_idle(row)
            audit['idleBudgetActivations'] += activated
            audit['idleBudgetRecoveries'] += recovered
    except (AssertionError,ValueError,KeyError,TypeError) as error:
        audit['protocolErrors'].append(repr(error))
    audit['candidateEmergencyDecisions'] = sum(r['source'] == 'emergency' for r in rows[0])
    audit['opponentEmergencyDecisions'] = (sum(r['source'] == 'emergency' for r in rows[1])
        if args.opponent == 'parent' else None)
    audit['opponentFallbackDecisions'] = (sum(bool(r.get('fallback',False)) for r in rows[1])
        if args.opponent == 'incumbent' else None)
    audit['passed'] = not (game['failure'] or result == '*' or audit['clockAnomalies'] or audit['protocolErrors'])
    (out/'audit.json').write_text(json.dumps(audit,indent=2)+'\n')
    print(json.dumps({k:v for k,v in game.items() if k != 'metrics'}),flush=True)
    if not audit['passed']: raise SystemExit('Preserved failed game; stop for review')


if __name__ == '__main__': main()
