"""Full-length comparison using the freshly qualified EP/containment-safe wire."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_lazy_material.local_screen import schedule, summarize, contracts
from benchmarks.misty_information_cost.wire_requalification import commands


def read(path):
    return json.loads(Path(path).read_text())


def match(plan, spec, out, plan_path):
    from referee import run_match
    from benchmarks.misty_information_cost.wire_audit_v2 import audit_game
    assert spec['stage'] == 'screen' and (spec['base'], spec['increment'], spec['maxPlies']) == (180, 2, 1000)
    ordered = commands(plan, spec, out, plan_path)
    save(out/'commands.json', ordered)
    start = time.monotonic()
    names = ['Information cost (Mac screen)', 'Combined correctness parent (Mac screen)']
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
        plies=len(replay['frames'])-1, seconds=time.monotonic()-start, strengthEvidence=True, evidenceHost='macOS', linuxValidated=False)
    save(out/'summary.json', summary)
    try:
        groups = [[json.loads(s) for s in (out/(role+'.jsonl')).read_text().splitlines()]
                  for role in ('candidate', 'parent')]
        checked = audit_game(plan, spec, replay, groups)
        for role, arm in (('candidate', 'cost'), ('parent', 'parent')):
            identity = read(out/(role+'-identity.json'))
            assert identity['arm'] == arm and identity['costEnabled'] == (role == 'candidate')
            from benchmarks.misty_information_cost.local_wire_v2 import expected_flags
            assert identity['runtimeFlags'] == expected_flags(role == 'candidate')
            assert identity['seedOnce'] and identity['counterfactualReach'] and identity['privateCastling']
            for path, digest in identity['hashes'].items():
                assert plan['hashes'][path] == digest == sha(ROOT/path)
        checked.update(summary=summary, errors=[], strengthEvidence=True, evidenceHost='macOS', linuxValidated=False)
    except BaseException as exc:
        save(out/'audit.json', dict(passed=False, summary=summary, errors=[repr(exc)]))
        raise
    save(out/'audit.json', checked)
    return checked



def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--index', type=int); parser.add_argument('--output', type=Path)
    parser.add_argument('--contracts', action='store_true')
    args = parser.parse_args(); plan = read(args.plan); specs = schedule(plan)
    if args.contracts:
        save(args.output/'result.json', contracts(plan, args.output)); return
    if args.index is not None:
        save(args.output/'result.json', match(plan, specs[args.index], args.output, args.plan)); return
    with locked_job(args.plan) as job:
        safety = read(ROOT/plan['safetyProtocol'])
        gate = read(ROOT/plan['safetyGate']); review = read(ROOT/plan['safetyReview'])
        assert gate['passed'] and review['passed'] and review['safetyGatePassed']
        assert review['currentSourceRuntimeQualified']
        assert gate['protocolSha256'] == review['protocolSha256'] == sha(ROOT/plan['safetyProtocol'])
        assert review['gateSha256'] == sha(ROOT/plan['safetyGate'])
        for field in ('manifest', 'parentSource', 'candidateSource', 'native', 'flags', 'policy'):
            assert plan[field] == safety[field], field
        for name, digest in safety['hashes'].items(): assert sha(ROOT/name) == digest, name
        save(job.out/'host.json', dict(platform=platform.platform(), cpuCount=os.cpu_count(), load=os.getloadavg()))
        save(job.out/'candidate-identity.json', dict(protocolSha256=sha(args.plan), sourcePins=plan['hashes'],
            nativeModuleHashes=job.runtime['nativeModuleHashes'], safetyGateSha256=sha(ROOT/plan['safetyGate']),
            safetyReviewSha256=sha(ROOT/plan['safetyReview']), defaultChanged=False, linuxValidated=False))
        folder = job.out/'contracts'
        job.run('contracts', [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(),
                '--contracts', '--output', folder], 60)
        assert read(folder/'result.json')['passed']
        for index, spec in enumerate(specs):
            label = f"screen-{spec['seed']}-{spec['color']}"; folder = job.out/label
            job.record(activeGame=spec, hostLoadBeforeGame=os.getloadavg())
            try:
                job.run(label, [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(),
                        '--index', index, '--output', folder], spec['wallSeconds'])
            finally:
                total = summarize(job.out, specs, job.state['attempts'][1:])
                save(job.out/'screen-summary.json', total)
                job.record(completedGames=total['completedGames'], points=total['points'],
                           technicalFailures=total['technicalFailures'], activeGame=None)
            assert total['cleanAudits']
            print(json.dumps({k:total[k] for k in ('completedGames', 'points', 'wins', 'draws', 'losses', 'partial')}), flush=True)
        assert not total['partial']
        save(job.out/'gate.json', dict(passed=total['passed'], summary=total, protocolSha256=sha(args.plan),
            completedAt=datetime.now(timezone.utc).isoformat(), sourcePins=len(plan['hashes']),
            strengthEvidence=True, evidenceHost='macOS', linuxValidated=False, goalComplete=False,
            next='Independent terminal audit; if advanced, separate Linux build/preflight and fresh evaluations. No automatic confirmation or promotion.'))


if __name__ == '__main__':
    main()
