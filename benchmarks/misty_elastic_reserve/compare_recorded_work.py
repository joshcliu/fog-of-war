"""Engine-free, post-hoc arena/Sketch5 work accounting on shared endpoints.

Different seeds, pending queues, and timed search histories prevent causal CPU
attribution. This is descriptive telemetry, not a speed benchmark or a gate.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[2]
ARENA = ROOT/'results/arena-fogitos-v4-monitor-2026-11-08'


def read(path):
    return Path(path).read_text()


def compare(plan_path):
    plan = json.loads(read(plan_path))
    out = ROOT/plan['output']
    for name, digest in plan['hashes'].items():
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest() == digest, name
    assert json.loads(read(out/'protocol.json')) == plan
    cases = []
    pins = {}
    for index, spec in enumerate(plan['cases'][:8]):
        decoded_path = ARENA/'decoded'/f"{spec['id']}.json"
        local_path = out/f'case-{index}-parent/turns.jsonl'
        summary_path = out/f'case-{index}-parent/result.json'
        feature_path = ROOT/spec['feature']
        for path in (decoded_path, local_path, summary_path, feature_path):
            pins[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
        decoded = json.loads(read(decoded_path))
        summary = json.loads(read(summary_path))
        feature = json.loads(read(feature_path))
        assert summary['passed'] and summary['id'] == spec['id']
        assert decoded['game'] == spec['id'] and decoded['side'] == spec['color']
        assert not decoded['malformed'] and feature['privateInputsOnly']
        local = [json.loads(line) for line in read(local_path).splitlines()]
        assert len(local) == summary['decisions']
        by_ply = {r['ply']: r for r in local}
        assert len(by_ply) == len(local)
        pairs = []
        for record in decoded['records']:
            if record['event'] != 'decision' or record['ply'] not in by_ply:
                continue
            arena = record['detail']; replay = by_ply[record['ply']]
            assert arena['digest'] == replay['digest']
            assert abs(arena['inputClockSeconds']-replay['inputClockSeconds']) < .00001
            assert abs(arena['budgetSeconds']-replay['budgetSeconds']) < .00001
            assert replay['recordedMoveNotFollowed']
            measures = {}
            for label, row in (('arena', arena), ('sketch5Parent', replay)):
                slices = row.get('sliceSummary')
                if slices is None:
                    slices = dict(steps=sum(s['steps'] for s in row['slices']),
                                  seconds=sum(s['seconds'] for s in row['slices']))
                assert slices['steps'] >= 0 and slices['seconds'] >= 0
                measures[label] = dict(
                    source=row['source'], move=row['move'], current=row['currentWorlds'],
                    pending=row['inputWorlds'], complete=row['enumerationComplete'],
                    beliefSeconds=row['beliefSeconds'], transitionsCumulative=row['transitions'],
                    sliceSteps=slices['steps'], sliceSeconds=slices['seconds'],
                    sliceStepsPerSecond=(slices['steps']/slices['seconds']
                        if slices['seconds'] > 0 and slices['steps'] > 0 else None))
            a = measures['arena']['sliceStepsPerSecond']
            b = measures['sketch5Parent']['sliceStepsPerSecond']
            pairs.append(dict(ply=record['ply'], digest=arena['digest'],
                arenaSeed=record['seed'], sketch5Seed=spec['seed'],
                arenaToSketch5WorkRate=(a/b if a is not None and b is not None else None),
                **measures))
        ratios = [p['arenaToSketch5WorkRate'] for p in pairs
                  if p['arenaToSketch5WorkRate'] is not None]
        cases.append(dict(id=spec['id'], color=spec['color'], sharedEndpoints=len(pairs),
            sources={label: dict(Counter(p[label]['source'] for p in pairs))
                     for label in ('arena', 'sketch5Parent')},
            medianArenaToSketch5WorkRate=median(ratios) if ratios else None,
            endpoints=pairs))
    return dict(checkedAt=datetime.now(timezone.utc).isoformat(), passed=True,
        design='Post-hoc descriptive accounting of all eight preselected arena streams; shared retained endpoints only.',
        cases=cases, inputSha256=pins, sourcePins=len(plan['hashes']),
        limitations=[
            'Arena logs are rolling tails; absent early decisions are not zeros.',
            'Both sources receive the same private history at shared endpoints, but use different seeds and timed internal states.',
            'Different queues and branch composition change the cost of a native step. Rates do not isolate CPU, contention or logging overhead.',
            'The Sketch5 probe follows recorded own moves, not its proposed moves. Neither matched action differences nor availability are counterfactual game outcomes.',
            'Steps count attempted work, not unique compatible boards or coverage.',
            'No new engine execution, calibration, selection gate, or strength evidence.'
        ], changesRegisteredGate=False, strengthEvidence=False, newGames=0)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    result = compare(args.plan)
    with args.output.open('x') as f:
        f.write(json.dumps(result, indent=2)+'\n')
    print(json.dumps([{
        k: v for k, v in c.items() if k != 'endpoints'
    } for c in result['cases']], indent=2))
