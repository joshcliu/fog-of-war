"""Read-only corruption tests for the prepared Linux gate and sampler telemetry."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def rejected(fn):
    try: fn()
    except (AssertionError, ValueError, KeyError): return
    raise AssertionError('Corrupted evidence accepted')


def gate(plan):
    from benchmarks.misty_balanced_roots.linux_preflight import audit_results
    target = json.loads((ROOT/plan['linuxProtocol']).read_text())
    parent = json.loads((ROOT/target['frozenParent']).read_text())
    assert target['flags'] == parent['flags']
    assert target['afterJob'] == 'sketch5-misty-early-guard-screens-v1'
    assert target['strengthGamesAuthorized'] is False
    source = ROOT/plan['mechanismOutput']; safety = ROOT/plan['safetyOutput']
    evidence = {}
    for a in target['attempts']:
        folder = safety if a['script'].endswith('/safety.py') else source
        evidence[a['id']] = json.loads((folder/a['id']/a['resultFile']).read_text())
    # Gate validation uses a synthetic seed translation of known local results.
    # This cannot create or imply a Linux preflight result.
    synthetic = deepcopy(evidence)
    for c in target['cases']: synthetic[c['id']]['case'] = c
    for c in target['wireCases']: synthetic[c['id']].update(seed=c['seed'], color=c['color'])
    result = audit_results(target, synthetic)
    assert result['passed'] and result['processes'] == 19 and not result['strengthGamesAuthorized']
    for mutation in ('missing', 'order', 'false-pass', 'parity', 'disabled', 'partial', 'slow', 'wrong-case', 'wrong-seed', 'no-activation'):
        bad = deepcopy(synthetic)
        if mutation == 'missing': bad.pop('partial-abort')
        elif mutation == 'order': bad = dict(reversed(list(bad.items())))
        elif mutation == 'false-pass': bad['contracts']['passed'] = False
        elif mutation == 'parity': bad['integration-off']['fingerprint']['move'] = 'a1a8'
        elif mutation == 'disabled': bad['integration-on']['sampling'][0]['applied'] = False
        elif mutation == 'partial': bad['partial-deadline']['originalUniformRootsRetained'] = False
        elif mutation == 'slow': bad[target['cases'][0]['id']]['timing'][0]['seconds'] = 99.
        elif mutation == 'wrong-case': bad[target['cases'][0]['id']]['case'] = dict(target['cases'][0], seed=-1)
        elif mutation == 'wrong-seed': bad[target['wireCases'][0]['id']]['seed'] = -1
        elif mutation == 'no-activation':
            for c in target['wireCases']: bad[c['id']]['applied'] = 0
        rejected(lambda: audit_results(target, bad))
    return dict(passed=True, mutationsRejected=10, syntheticAggregationOnly=True,
        linuxPreflightPassed=False, dispatchAllowed=False, strengthEvidence=False)


def replay(plan, case):
    from benchmarks.misty_balanced_roots.safety import audit_sampling
    from benchmarks.misty_bridge.adapter import PrivateHistory
    folder = ROOT/plan['safetyOutput']/case
    replay = json.loads((folder/'replay.json').read_text())
    rows = [json.loads(s) for s in (folder/'candidate.jsonl').read_text().splitlines()]
    side = case.endswith('white'); color = 'white' if side else 'black'
    history = PrivateHistory(side); seen = -1; applied = 0; mutations = 0
    for row in rows:
        while seen < row['ply']:
            seen += 1; history.accept(replay['frames'][seen][color])
        applied += audit_sampling(row, history, side)
        if not any(e['applied'] for e in row['balancedRoots']): continue
        for mutation in ('digest', 'generation', 'weight', 'quota', 'duplicates', 'observation'):
            bad = deepcopy(row); e = bad['balancedRoots'][0]
            if mutation == 'digest': e['digest'] = 'stale'
            elif mutation == 'generation': e['generation'] = -1
            elif mutation == 'weight': e['equalRootWeights'] = False
            elif mutation == 'quota': e['stratumSamples'] = [7, 8, 8, 9]
            elif mutation == 'duplicates': bad['roots'][0] = bad['roots'][1]
            elif mutation == 'observation': bad['roots'][0] = '4k3/8/8/8/8/8/8/4K3 '+('w' if side else 'b')+' - - 0 1'
            rejected(lambda: audit_sampling(bad, history, side)); mutations += 1
    return dict(passed=True, decisions=len(rows), applied=applied, mutationsRejected=mutations,
        strengthEvidence=False)


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--case'); a = p.parse_args(); plan = json.loads(a.plan.read_text())
    if a.case:
        result = gate(plan) if a.case == 'gate' else replay(plan, a.case)
        print(json.dumps(result)); return
    with locked_job(a.plan) as job:
        results = []
        for case in ['gate', *plan['wireCases']]:
            folder = job.run(case, [job.runtime['pythonPath'], __file__, '--plan', a.plan.resolve(), '--case', case], 30)
            result = json.loads((folder/'stdout.txt').read_text().splitlines()[-1]); assert result['passed']; results.append(result)
        save(job.out/'gate.json', dict(passed=True, processes=len(results), results=results,
            linuxProtocolSha256=sha(ROOT/plan['linuxProtocol']), linuxPreflightPassed=False,
            strengthEvidence=False, dispatchAllowed=False))


if __name__ == '__main__': main()
