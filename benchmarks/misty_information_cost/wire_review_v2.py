"""Closed-cohort provenance and independent referee audit; no bot execution."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_information_cost.wire_v2 import commands, gate
from benchmarks.misty_information_cost.wire_audit_v2 import audit_game


def read(path):
    return json.loads(Path(path).read_text())


def reject_corruptions(plan, spec, replay, groups):
    """Prices, private roots, clocks and continuation values are testable claims."""
    row_index = next(i for i, r in enumerate(groups[0])
                     if r['informationCost']['state'] is not None
                     and 'physicalRootValue' in r['informationCost']['state'])
    kinds = ('price', 'partition', 'blueprint', 'digest', 'truncated',
             'root', 'clock', 'disabled', 'policy', 'wrong-next-value')
    rejected = []
    for kind in kinds:
        copied = deepcopy(groups); row = copied[0][row_index]
        report = row['informationCost']; state = report['state']
        if kind == 'price':
            key = next(iter(state['actionCosts'])); state['actionCosts'][key] += .01
        elif kind == 'partition': state['partitions'][0]['groupSizes'][0] += 1
        elif kind == 'blueprint': state['physicalRootValue'] += .1
        elif kind == 'digest': state['digest'] += 'corrupted'
        elif kind == 'truncated': row['truncated'] = True
        elif kind == 'root': report['pricedRoots'][0] = '8/8/8/8/8/8/8/8 w - - 0 1'
        elif kind == 'clock': row['budgetSeconds'] += .5
        elif kind == 'disabled': report['enabled'] = False
        elif kind == 'policy': report['policy'][next(iter(report['policy']))] += .5
        elif kind == 'wrong-next-value': report['previousValueAfter'] += .1
        try:
            audit_game(plan, spec, replay, copied)
        except (AssertionError, ValueError, KeyError, TypeError):
            rejected.append(kind)
        else:
            raise AssertionError('Accepted corrupted wire evidence: '+kind)
    return rejected


def review(plan):
    protocol_path = ROOT/plan['wireProtocol']; wire_plan = read(protocol_path)
    base = ROOT/wire_plan['output']
    assert read(base/'protocol.json') == wire_plan
    progress = read(base/'progress.json')
    assert progress['status'] == 'completed' and progress['active'] is None
    assert progress['completedGames'] == 8 and len(progress['attempts']) == 11
    assert read(base/'configuration-contracts/result.json')['flagsRestoredAfterReset']
    assert read(base/'startup-gate.json')['passed']
    first = progress['attempts'][0]
    assert first['id'] == 'configuration-contracts' and first['returncode'] == 0 and first['error'] is None
    for name, digest in wire_plan['hashes'].items():
        assert sha(ROOT/name) == digest, name
    results = []; contract_input = None
    for spec, attempt in zip(wire_plan['startupGames']+wire_plan['games'], progress['attempts'][1:]):
        label = f"{spec['stage']}-{spec['seed']}-{spec['color']}"; folder = base/label
        assert attempt['id'] == label and attempt['status'] == 'completed'
        assert attempt['returncode'] == 0 and attempt['error'] is None
        assert attempt['seconds'] <= spec['wallSeconds']+5 and attempt['peakRssBytes'] < 6*1024**3
        ordered = commands(wire_plan, spec, folder, protocol_path)
        assert read(folder/'commands.json') == ordered
        groups = [[json.loads(s) for s in (folder/(role+'.jsonl')).read_text().splitlines()]
                  for role in ('candidate', 'parent')]
        replay = read(folder/'replay.json'); summary = read(folder/'summary.json')
        assert (summary['seed'], summary['color'], summary['stage']) == (spec['seed'], spec['color'], spec['stage'])
        assert summary['result'] == replay['result'] and summary['reason'] == replay['reason']
        assert summary['plies'] == len(replay['frames'])-1
        score = .5 if replay['result'] == '1/2-1/2' else float(
            replay['result'] == ('1-0' if spec['color'] == 'white' else '0-1'))
        assert summary['score'] == score and summary['failure'] is None and summary['strengthEvidence'] is False
        checked = audit_game(wire_plan, spec, replay, groups)
        checked.update(summary=summary, errors=[])
        assert checked == read(folder/'audit.json') == read(folder/'result.json')
        for role, arm in (('candidate', 'cost'), ('parent', 'parent')):
            ident = read(folder/(role+'-identity.json'))
            assert ident['arm'] == arm and ident['costEnabled'] == (role == 'candidate')
            from benchmarks.misty_information_cost.local_wire_v2 import expected_flags
            assert ident['runtimeFlags'] == expected_flags(role == 'candidate')
            assert ident['seedOnce'] and ident['counterfactualReach'] and ident['privateCastling']
            assert ident['defaultChanged'] is False
            for name, digest in ident['hashes'].items():
                assert wire_plan['hashes'][name] == digest == sha(ROOT/name)
        if contract_input is None and checked['physicalExports']:
            contract_input = (wire_plan, spec, replay, groups)
        if spec['stage'] == 'startup':
            assert checked['appliedDecisions'] > 0
        else:
            results.append(dict(spec=spec, result=checked))
    recomputed = gate(results); recorded = read(base/'gate.json')
    assert all(recorded[k] == v for k, v in recomputed.items())
    assert recorded['protocolSha256'] == sha(protocol_path)
    assert recorded['sourcePins'] == len(wire_plan['hashes'])
    assert progress['safetyGatePassed'] == recomputed['passed']
    corruptions = reject_corruptions(*contract_input) if contract_input is not None else []
    assert not recomputed['passed'] or len(corruptions) == 10
    return dict(passed=True, safetyGatePassed=recomputed['passed'], games=8,
        decisions=sum(sum(r['result']['decisions']) for r in results),
        sourcePins=len(wire_plan['hashes']), protocolSha256=sha(protocol_path), gateSha256=sha(base/'gate.json'),
        rejectedCorruptions=corruptions, results=results, newGames=0, strengthEvidence=False,
        defaultChanged=False, linuxValidated=False,
        next='Only a passing safety gate and this independent audit permit a separately preregistered strength screen.')


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--review', action='store_true'); parser.add_argument('--output', type=Path)
    args = parser.parse_args(); plan = read(args.plan)
    if args.review:
        save(args.output/'audit.json', review(plan)); return
    with locked_job(args.plan) as job:
        folder = job.run('review', [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(),
                                   '--review', '--output', job.out/'review'], 180)
        result = read(folder/'audit.json'); assert result['passed']
        job.record(auditPassed=True, safetyGatePassed=result['safetyGatePassed'])


if __name__ == '__main__':
    main()
