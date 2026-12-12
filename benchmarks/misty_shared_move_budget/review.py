"""Independent accounting/provenance audit; does not rerun inference or games."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(path): return json.loads(Path(path).read_text())
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def review(plan_path):
    plan = read(plan_path); out = ROOT/plan['output']; progress = read(out/'progress.json')
    job = read(ROOT/'results/local-jobs'/plan['id']/'state.json')
    assert job['status'] == progress['status'] == 'completed' and job['returncode'] == 0
    assert read(out/'protocol.json') == plan and job['planSha256'] == sha(plan_path)
    assert plan['registeredAt'] < job['startedAt'] < job['finishedAt']
    assert [a['id'] for a in progress['attempts']] == ['contracts', 'private']
    for attempt in progress['attempts']:
        assert attempt['status'] == 'completed' and attempt['returncode'] == 0 and attempt['error'] is None
        assert attempt['seconds'] <= plan['childSeconds'] and attempt['peakRssBytes'] < 6*1024**3
    for name, value in plan['hashes'].items():
        assert sha(ROOT/name) == value, name
        if name.startswith('benchmarks/'): assert sha(out/'source-snapshot'/name) == value, name
    contracts = read(out/'contracts/result.json'); result = read(out/'private/result.json'); gate = read(out/'gate.json')
    assert contracts['passed'] and contracts['officialTransitions'] == 158 and contracts['validTrajectoryWindows'] == 3456
    assert contracts['special'] == dict(castles=4, promotions=16, enPassant=2)
    assert len(contracts['exactSetCases']) == plan['exactCases']
    assert all(c['worlds'] > 0 and c['filteredVisits'] <= c['oracleVisits'] <= plan['maximumExactVisits'] for c in contracts['exactSetCases'])
    assert contracts['distinctPieceDemo']['individual'] and not contracts['distinctPieceDemo']['shared']
    inputs = read(ROOT/plan['privateInputs']); assert len(inputs) == len(result['cases'])
    audit_name = next(p for p in plan['hashes'] if 'closed-review' in p and p.endswith('.json'))
    audit = read(ROOT/audit_name); expected = []
    for game in audit['games']:
        label = f"{game['arm']}-screen-{game['seed']}-{game['color']}"
        folder = ROOT/'results/sketch5-misty-issue-cohort-2026-11-11-v1'/label/'game'
        stem = f"{game['seed']}-{game['color']}"; replay_path = folder/(stem+'.json')
        assert sha(replay_path) == audit['evidenceHashes'][str(replay_path.relative_to(ROOT))]
        replay = read(replay_path)
        for who, suffix in [('candidate', '-metrics.jsonl'), ('parent', '-opponent-metrics.jsonl')]:
            path = folder/(stem+suffix)
            assert sha(path) == audit['evidenceHashes'][str(path.relative_to(ROOT))]
            rows = [json.loads(s) for s in path.read_text().splitlines()]; side = game[who]['side']; seen = set()
            for threshold in (20, 40):
                row = next((r for r in rows if r['ply'] >= threshold and r['ply']+8 < len(replay['frames']) and r['source'] == 'search' and r['roots']), None)
                if row is None or row['ply'] in seen: continue
                ply = row['ply']; seen.add(ply); events = []
                for p in range(ply, ply+8):
                    own = (p%2 == 0) == (side == 'white'); frame = replay['frames'][p+1]
                    events.append(dict(own=own, move=frame['move'] if own else None, view=frame[side]))
                expected.append(dict(id=f'{label}-{who}-{ply}', game=label, side=side,
                    startPly=ply, availableThroughPly=ply+8, view=replay['frames'][ply][side], roots=row['roots'], events=events))
    assert inputs == expected, 'Selection or private input boundary changed'
    queries = survivors = additional = 0; improved = set()
    for source, case in zip(inputs, result['cases'], strict=True):
        assert case['id'] == source['id'] and case['game'] == source['game']
        assert [r['fen'] for r in case['rows']] == source['roots']
        assert all(type(r['individual']) is bool and type(r['shared']) is bool and (not r['shared'] or r['individual']) for r in case['rows'])
        before = sum(r['individual'] for r in case['rows']); after = sum(r['shared'] for r in case['rows'])
        assert (len(case['rows']), before, after) == (case['roots'], case['individualSurvivors'], case['sharedSurvivors'])
        queries += len(case['rows']); survivors += before; additional += before-after
        if before > after: improved.add(case['game'])
    useful = queries >= plan['minimumRootQueries'] and survivors > 0 and additional/survivors >= plan['minimumAdditionalFraction'] and len(improved) >= plan['minimumImprovedGames']
    assert result['rootQueries'] == gate['rootQueries'] == queries
    assert result['individualSurvivors'] == gate['individualSurvivors'] == survivors
    assert result['additionalRejections'] == gate['additionalRejections'] == additional
    assert result['improvedGames'] == gate['improvedGames'] == sorted(improved)
    assert result['additionalFraction'] == additional/survivors
    assert result['useful'] == gate['passed'] == useful
    assert gate['completed'] and gate['integrityPassed'] and not gate['newGames'] and not gate['defaultChanged']
    log = (ROOT/'results/local-jobs'/plan['id']/'run.log').read_text()
    assert 'Acquired compute slot: '+plan['id'] in log and 'Released compute slot: '+plan['id'] in log
    return dict(passed=True, checkedAt=datetime.now(timezone.utc).isoformat(), planSha256=sha(plan_path),
        reviewerSha256=sha(__file__), pins=len(plan['hashes']), cases=len(inputs), rootQueries=queries,
        individualSurvivors=survivors, additionalRejections=additional, improvedGames=len(improved),
        gatePassed=useful, actualInferenceRerun=False, engineCalls=0, newGames=0,
        boundariesVerified=True, defaultChanged=False,
        limits='Independent completion, selection, privacy and arithmetic review; correctness checks ran in the separate recorded contracts process.')


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True); parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(); result = review(args.plan)
    with args.output.open('x') as stream: json.dump(result, stream, indent=2); stream.write('\n')
    print(json.dumps(result))


if __name__ == '__main__': main()
