"""Fresh 24-game Mac screen; separate from safety and all Linux cohorts."""
import argparse
import json
import os
from pathlib import Path
import platform
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_threat_strata.game_study import commands


def read(path):
    return json.loads(Path(path).read_text())


def game(plan, spec, out, plan_path):
    from referee import run_match
    from benchmarks.misty_threat_strata.game_audit import audit_game
    from benchmarks.misty_threat_strata.wire import FLAGS
    ordered = commands(plan, spec, out, plan_path)
    save(out / 'commands.json', ordered)
    names = ['Threat-stratified roots (Mac screen)', 'Frozen combined parent (Mac screen)']
    if spec['color'] == 'black':
        names.reverse()
    start = time.monotonic()
    replay = run_match(*ordered, base=spec['base'], increment=spec['increment'],
                       max_plies=spec['maxPlies'], white_name=names[0], black_name=names[1])
    save(out / 'replay.json', replay)
    result = replay['result']
    score = (None if result == '*' else .5 if result == '1/2-1/2' else
             float(result == ('1-0' if spec['color'] == 'white' else '0-1')))
    summary = dict(spec, result=result, score=score, reason=replay['reason'],
                   failure=replay.get('failedSide'), plies=len(replay['frames']) - 1,
                   seconds=time.monotonic() - start, strengthEvidence=True, evidenceHost='macOS')
    # Persist the actual outcome before any post-game assertion; failures count.
    save(out / 'summary.json', summary)
    try:
        groups = [[json.loads(line) for line in (out / (role + '.jsonl')).read_text().splitlines()]
                  if (out / (role + '.jsonl')).exists() else [] for role in ('candidate', 'parent')]
        audit = audit_game(plan, spec, replay, groups)
        identities = [read(out / (role + '-identity.json')) for role in ('candidate', 'parent')]
        for i, identity in enumerate(identities):
            assert identity['threatStrata'] == (i == 0) and identity['runtimeFlags'] == FLAGS
            for path, digest in identity['hashes'].items():
                assert plan['hashes'][path] == digest == sha(ROOT / path)
        assert identities[0]['hashes'] == identities[1]['hashes']
        audit.update(summary=summary, errors=[], strengthEvidence=True)
        save(out / 'audit.json', audit)
        return audit
    except BaseException as exc:
        save(out / 'audit.json', dict(passed=False, summary=summary, errors=[repr(exc)]))
        raise


def tally(job):
    closed = [read(f) for f in job.out.glob('screen-*/summary.json')]
    save(job.out / 'closed-games.json', closed)
    points = sum(g['score'] or 0 for g in closed)
    failures = sum(bool(g['failure']) for g in closed)
    job.record(screenGames=len(closed), points=points, failures=failures,
               wins=sum(g['score'] == 1 for g in closed), draws=sum(g['score'] == .5 for g in closed),
               losses=sum(g['score'] == 0 for g in closed),
               failedAttempts=[a['id'] for a in job.state['attempts'] if a['status'] == 'failed'])
    return points, failures


def screen_gate(specs, summaries, audits):
    """Only the full registered schedule can advance, including all failures."""
    expected = {(s['seed'], s['color']) for s in specs}
    assert len(specs) == len(expected) == 24
    keys = [(s['seed'], s['color']) for s in summaries]
    assert len(keys) == len(set(keys)) and set(keys) <= expected
    for item in summaries:
        result = item['result']
        assert result in ('1-0', '0-1', '1/2-1/2', '*')
        score = (None if result == '*' else .5 if result == '1/2-1/2' else
                 float(result == ('1-0' if item['color'] == 'white' else '0-1')))
        assert item['score'] == score
    points = sum(s['score'] or 0 for s in summaries)
    checks = dict(complete=set(keys) == expected,
                  clean=len(audits) == len(summaries) and all(a['passed'] for a in audits),
                  points=points >= 15,
                  zeroForfeits=all(s['failure'] is None and s['result'] != '*' for s in summaries))
    return dict(passed=all(checks.values()), checks=checks, points=points, games=len(summaries))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--index', type=int)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    plan = read(args.plan)
    assert plan['purpose'] == 'strength-screen'
    assert plan['status'] == 'registered'
    if args.index is not None:
        try:
            save(args.output / 'result.json', game(plan, plan['games'][args.index], args.output, args.plan))
        except BaseException as exc:
            save(args.output / 'failure.json', dict(passed=False, error=repr(exc)))
            raise
        return
    safety = read(ROOT / plan['safetyReview'])
    assert safety['passed'] and safety['safetyGames'] == 8
    assert safety['candidateForfeits'] == safety['parentForfeits'] == 0
    assert safety['ordinaryPrivateHistory'] and not safety['preparationOutsideClock']
    assert plan['minimumPoints'] == 15 and not plan['automaticConfirmation']
    assert len(plan['games']) == 24 and len({(g['seed'], g['color']) for g in plan['games']}) == 24
    seeds = {g['seed'] for g in plan['games']}
    assert len(seeds) == 12
    assert all({g['color'] for g in plan['games'] if g['seed'] == seed} == {'white', 'black'} for seed in seeds)
    assert all(g['stage'] == 'screen' and g['base'] == 180 and g['increment'] == 2 for g in plan['games'])
    with locked_job(args.plan) as job:
        job.env.update(PYTHONPATH=os.pathsep.join(map(str, [ROOT / plan['native'],
                       ROOT / plan['source'] / 'src', ROOT, ROOT / 'vendor/mit-starter'])))
        save(job.out / 'host.json', dict(platform=platform.platform(), cpuCount=os.cpu_count(),
                                        load=os.getloadavg()))
        job.record(strengthEvidence=True, partial=True)
        reviews = []
        for index, spec in enumerate(plan['games']):
            label = f"screen-{spec['seed']}-{spec['color']}"
            folder = job.out / label
            job.record(activeGame=spec)
            try:
                job.run(label, [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(),
                               '--index', index, '--output', folder], spec['wallSeconds'])
            finally:
                points, failures = tally(job)
            result = read(folder / 'audit.json')
            assert result['passed']
            reviews.append(result)
        gate = screen_gate(plan['games'], read(job.out / 'closed-games.json'), reviews)
        save(job.out / 'gate.json', dict(gate, results=reviews,
             protocolSha256=sha(args.plan), strengthEvidence=True,
             evidenceHost='macOS', linuxValidated=False, defaultChanged=False, confirmationPassed=False,
             next='Independent audit and private game analysis. A screen pass permits fresh qualification/confirmation only; no automatic default or arena upload.'))
        job.record(activeGame=None, partial=False, screenPassed=gate['passed'])


if __name__ == '__main__':
    main()
