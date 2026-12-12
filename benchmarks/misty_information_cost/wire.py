"""Preregistered sequential capped safety, not a playing-strength screen."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def read(path):
    return json.loads(Path(path).read_text())


def commands(plan, spec, out, plan_path):
    runtime = read(ROOT/plan['manifest'])
    values = []
    for i, (arm, role) in enumerate(zip(('cost', 'parent'), ('candidate', 'parent'))):
        values.append([runtime['pythonPath'], str(ROOT/'benchmarks/misty_information_cost/local_wire.py'),
            '--arm', arm, '--cost-plan', str(plan_path.resolve()),
            '--identity-output', str(out/(role+'-identity.json')),
            '--bounded', '--king-guard', '--deadline-contract', '--seed', str(spec['seed']+i*1000000),
            '--stockfish', runtime['stockfish'], '--metrics', str(out/(role+'.jsonl'))])
    return values if spec['color'] == 'white' else values[::-1]


def wire(plan, spec, out, plan_path):
    from referee import run_match
    from benchmarks.misty_information_cost.wire_audit import audit_game
    ordered = commands(plan, spec, out, plan_path)
    save(out/'commands.json', ordered)
    start = time.monotonic()
    names = ['Information cost (Mac safety)', 'Combined correctness parent (Mac safety)']
    if spec['color'] == 'black':
        names.reverse()
    replay = run_match(*ordered, base=spec['base'], increment=spec['increment'], max_plies=spec['maxPlies'],
                       white_name=names[0], black_name=names[1])
    save(out/'replay.json', replay)
    result = replay['result']
    score = None if result == '*' else .5 if result == '1/2-1/2' else float(
        result == ('1-0' if spec['color'] == 'white' else '0-1'))
    summary = dict(seed=spec['seed'], color=spec['color'], stage=spec['stage'],
        result=result, score=score, reason=replay['reason'], failure=replay.get('failedSide'),
        plies=len(replay['frames'])-1, seconds=time.monotonic()-start, strengthEvidence=False)
    save(out/'summary.json', summary)
    try:
        groups = [[json.loads(s) for s in (out/(role+'.jsonl')).read_text().splitlines()]
                  for role in ('candidate', 'parent')]
        checked = audit_game(plan, spec, replay, groups)
        for role, arm in (('candidate', 'cost'), ('parent', 'parent')):
            identity = read(out/(role+'-identity.json'))
            assert identity['arm'] == arm and identity['costEnabled'] == (role == 'candidate')
            assert identity['seedOnce'] and identity['counterfactualReach'] and identity['privateCastling']
            for path, digest in identity['hashes'].items():
                assert plan['hashes'][path] == digest == sha(ROOT/path)
        checked.update(summary=summary, errors=[])
    except BaseException as exc:
        save(out/'audit.json', dict(passed=False, summary=summary, errors=[repr(exc)]))
        raise
    save(out/'audit.json', checked)
    return checked


def gate(results):
    normal = [r['result'] for r in results if r['spec']['stage'] == 'normal']
    checks = dict(allEight=len(results) == 8,
        allClean=all(r['result']['passed'] and not r['result']['summary']['failure'] for r in results),
        ordinaryActivations=sum(r['appliedDecisions'] for r in normal) >= 20,
        variedCosts=sum(r['variedDecisions'] for r in normal) >= 10,
        bothColors=all(any(r['spec']['stage'] == 'normal' and r['spec']['color'] == side
                          and r['result']['variedDecisions'] > 0 for r in results)
                       for side in ('white', 'black')))
    return dict(passed=all(checks.values()), checks=checks, games=results, strengthEvidence=False,
                linuxValidated=False, automaticGames=False, defaultChanged=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--index', type=int)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args(); plan = read(args.plan)
    if args.index is not None:
        save(args.output/'result.json', wire(plan, plan['games'][args.index], args.output, args.plan))
        return
    assert read(ROOT/plan['mechanismProgress'])['status'] == 'completed'
    assert read(ROOT/plan['mechanismGate'])['passed']
    with locked_job(args.plan) as job:
        results = []
        for i, spec in enumerate(plan['games']):
            label = f"{spec['stage']}-{spec['seed']}-{spec['color']}"
            folder = job.out/label
            job.record(activeGame=spec)
            job.run(label, [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(),
                           '--index', i, '--output', folder], spec['wallSeconds'])
            result = read(folder/'result.json'); assert result['passed']
            results.append(dict(spec=spec, result=result))
            job.record(completedGames=len(results), activeGame=None,
                       diagnosticPoints=sum(r['result']['summary']['score'] for r in results))
            print(json.dumps(result['summary']), flush=True)
        result = gate(results)
        result.update(protocolSha256=sha(args.plan), sourcePins=len(plan['hashes']),
            next='Independent full safety audit before separately registered 24-game Mac parent comparison; no automatic games.')
        save(job.out/'gate.json', result)
        job.record(safetyGatePassed=result['passed'])


if __name__ == '__main__':
    main()
