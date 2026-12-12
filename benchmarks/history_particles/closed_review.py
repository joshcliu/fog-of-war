"""Re-audit sealed remote outputs locally; no fitting, sampling or new games."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.history_particles.review import audit, truth_audit
from benchmarks.history_particles.study import read, save, sha


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    a = p.parse_args()
    review = read(a.plan)
    out = ROOT / review['output']
    out.mkdir(exist_ok=False)
    began = time.monotonic()
    try:
        with compute_slot(review['id']):
            assert {p: sha(ROOT/p) for p in review['hashes']} == review['hashes']
            status = read(ROOT/review['closedStatus'])
            protocol = read(ROOT/review['studyProtocol'])
            assert status['state']['id'] == protocol['id']
            assert status['state']['status'] == 'completed' and status['state']['exitCode'] == 0
            assert status['processPresent'] is False
            base = ROOT / protocol['output']
            assert read(base/'terminal.json')['provenancePassed']
            assert read(base/'inputs-before.json') == read(base/'inputs-after.json') == protocol['hashes']
            assert {p: sha(ROOT/p) for p in protocol['hashes']} == protocol['hashes']
            rows = read(base/'results.json')
            by_id = {r['id']: r for r in rows}
            assert len(by_id) == len(rows) == len(protocol['jobs']) == 36
            assert len({j['seed'] for j in protocol['jobs']}) == len(rows)
            summaries = []
            for job in protocol['jobs']:
                folder = ROOT/job['folder']
                private, export = read(folder/'query.json'), read(folder/'histories.json')
                assert set(private) == {'side','observations','ownMoves','liveEndpoint'}
                result = audit(private, export)
                assert result == read(folder/'audit.json')
                truth = truth_audit(private, export, read(ROOT/protocol['truthReplays'][job['case']]))
                assert truth == read(folder/'truth-audit.json')
                row = by_id[job['id']]
                assert all(row[k] == v for k, v in {**result, **truth}.items())
                assert row['state'] == export['state'] and row['transitions'] == export['transitions']
                assert row['completedPlies'] == export['completedPlies']
                assert row['elapsedPassed'] and row['seconds'] <= job['seconds'] + .5
                assert row['maxSliceSeconds'] <= job['sliceSeconds'] + .5
                assert len(row['cpu']) == 1 and row['cpu'][0] in protocol['cpus']
                summaries.append(row)
            grouped = {}
            for ply in (8,16,24):
                group = [r for r in summaries if r['ply'] == ply]
                states = Counter(r['state'] for r in group)
                grouped[str(ply)] = dict(cases=len(group), states=dict(states),
                    histories=sum(r['histories'] for r in group),
                    distinctHistories=sum(r['distinctHistories'] for r in group),
                    distinctEndpoints=sum(r['distinctEndpoints'] for r in group),
                    actualEndpoints=sum(r['actualEndpointPresent'] for r in group),
                    meanSeconds=sum(r['seconds'] for r in group)/len(group),
                    meanCompletedPlies=sum(r['completedPlies'] for r in group)/len(group))
            gate = read(base/'gate.json')
            assert gate['mechanics'] and gate['cases'] == len(rows)
            assert gate['complete'] == sum(r['state'] == 'complete' for r in rows)
            assert gate['exhausted'] == sum(r['state'] == 'exhausted' for r in rows)
            assert gate['incomplete'] == sum(r['state'] == 'running' for r in rows)
            assert gate['histories'] == sum(r['histories'] for r in rows)
            assert gate['actualEndpoints'] == sum(r['actualEndpointPresent'] for r in rows)
            save(out/'review.json', dict(passed=True, study=protocol['id'], cases=len(rows),
                historiesAudited=gate['histories'], byPly=grouped,
                meanTransitionsPerSecond=sum(r['transitions'] for r in rows)/sum(r['seconds'] for r in rows),
                maxSliceSeconds=max(r['maxSliceSeconds'] for r in rows),
                sourceFiles=len(protocol['hashes']), seconds=time.monotonic()-began,
                scope='Closed-artifact replay/aggregate audit, not a new sample, efficacy qualification or strength test'))
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error),seconds=time.monotonic()-began))
        raise


if __name__ == '__main__':
    main()
