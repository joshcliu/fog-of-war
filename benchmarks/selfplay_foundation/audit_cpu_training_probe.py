"""Passive CPU-probe audit: provenance, complete games, and update accounting."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from benchmarks.selfplay_foundation.audit_league import audit_collection


def read(path): return json.loads(path.read_text())
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(); plan = read(args.plan); folder = ROOT / plan['output']
    gate = read(folder / 'gate.json'); progress = read(folder / 'progress.json')
    assert gate['passed'] and read(folder / 'protocol.json') == plan
    assert gate['newPlayingCheckpoint'] is False and not list(folder.rglob('*.pt'))
    assert all(sha(ROOT / p) == h for p, h in plan['hashes'].items())
    assert sha(folder / 'environment.txt') == plan['runtime']['freezeSha256']
    assert len(gate['contracts']) == len(plan['contracts'])
    assert [x['file'] for x in gate['contracts']] == plan['contracts']
    assert all(x['returncode'] == 0 for x in gate['contracts'])
    assert gate['runs'] == progress['runs']
    report = dict(checkedAt=datetime.now(timezone.utc).isoformat(), planSha256=sha(args.plan),
                  runs=[], evidenceHashes={}, policyCalls=0, engineCalls=0, strengthEvidence=False)
    seen = set(); config = plan['training']
    for spec, row in zip(plan['runs'], gate['runs'], strict=True):
        assert spec['id'] == row['id']; expected = plan['warmStart']['stateDigest']
        assert read(folder / spec['id'] / 'summary.json') == row
        batches = []; decisions = 0
        for index in range(config['batchesPerArm']):
            path = folder / spec['id'] / f'batch-{index+1:05d}'
            request = read(path / 'request.json'); collection = read(path / 'collection.json')
            update = read(path / 'update.json'); matches = request['matches']
            start = spec['gameSeedStart'] + index * config['gamesPerBatch']
            seeds = list(range(start, start + config['gamesPerBatch']))
            assert [x['seed'] for x in matches] == seeds and not seen.intersection(seeds)
            seen.update(seeds)
            assert [x['learnerWhite'] for x in matches] == [True, False] * (len(seeds)//2)
            assert sum(x['opponent'] != 'current' for x in matches) == 2 * spec['pastPairs']
            assert all(matches[k]['opponent'] == matches[k+1]['opponent'] for k in range(0,len(seeds),2))
            known = {s['id']: s['stateDigest'] for s in plan['snapshots']}
            opponents = {x['opponent']: expected if x['opponent'] == 'current' else known[x['opponent']] for x in matches}
            assert request['behaviorDigest'] == update['beforeDigest'] == expected
            audit = audit_collection(collection, matches, expected, opponents)
            assert audit == read(path / 'private-audit.json')
            count = audit['privateDecisions']; decisions += count
            assert count == update['decisions'] == update['behaviorAudit']['decisions']
            assert max(update['behaviorAudit']['maxLogprobError'], update['behaviorAudit']['maxValueError']) <= update['behaviorAudit']['tolerance']
            assert update['optimizerSteps'] == sum(x['applied'] for x in update['minibatches']) > 0
            assert update['afterDigest'] != expected
            for minibatch in update['minibatches']:
                assert all(math.isfinite(x) for x in minibatch.values() if isinstance(x,float))
            expected = update['afterDigest']
            timing = row['batches'][index]
            assert timing['decisions'] == count and timing['games'] == len(seeds)
            assert timing['collectionSeconds'] == collection['elapsedSeconds']
            assert timing['updateSeconds'] == update['seconds']
            for name in ('request.json','collection.json','update.json','private-audit.json','private-histories.npz'):
                report['evidenceHashes'][str((path/name).relative_to(ROOT))] = sha(path/name)
            batches.append(dict(index=index+1, decisions=count, games=len(seeds),
                optimizerSteps=update['optimizerSteps'], behaviorAudit=update['behaviorAudit']))
        assert row['updates'] == len(batches) and row['decisions'] == decisions
        assert row['games'] == len(batches)*config['gamesPerBatch'] and row['finalDigest'] == expected
        assert row['decisionsPerSecond'] == decisions/row['seconds'] and row['frozenSnapshotsUnchanged']
        report['runs'].append(dict(id=spec['id'], games=row['games'], decisions=decisions,
            decisionsPerSecond=row['decisionsPerSecond'], seconds=row['seconds'],
            projected500kSeconds=500000/row['decisionsPerSecond'], peakParentRssBytes=row['peakParentRssBytes'], batches=batches))
    assert len(seen) == gate['games'] == plan['expectedGames']
    feasible = all(r['decisionsPerSecond'] >= plan['minimumDecisionsPerSecond'] for r in report['runs'])
    assert gate['cpuTrainingFeasible'] == feasible
    report.update(passed=True, games=len(seen), cpuTrainingFeasible=feasible,
        limitations=['Short probe, not a sustained throughput guarantee or strength result.',
            'Replays private event digests and recorded actions; numerical PPO replay was checked by the frozen learner.',
            'Numeric episode archives are preserved and hashed; this passive review does not rerun optimization.'])
    with args.output.open('x') as handle: json.dump(report, handle, indent=2); handle.write('\n')
    print(json.dumps({k:report[k] for k in ('passed','games','cpuTrainingFeasible','policyCalls','strengthEvidence')}))


if __name__ == '__main__': main()
