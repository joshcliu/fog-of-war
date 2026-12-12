"""Parallel external-sampling diagnostic; no chess engines or playing integration."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import signal
import statistics
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.sampled_solver.study import hardware, save, sha


def summarize(rows, plan):
    comparisons = []
    for index, row in sorted(rows.items()):
        modes = {}
        for mode in ('work', 'time'):
            pairs = []
            for j in range(len(plan['cases'][index]['seeds'])):
                group = {r['sampled']: r['points'][-1] for r in row['runs'] if r['mode'] == mode and r['pair'] == j}
                d, s = group[False], group[True]
                pairs.append(dict(pair=j, denseGap=d['gap'], sampledGap=s['gap'],
                                  gapRatio=s['gap']/max(d['gap'], 1e-9),
                                  timeRatio=s['solveSeconds']/d['solveSeconds'],
                                  visitRatio=s['visits']/d['visits']))
            modes[mode] = dict(pairs=pairs, medianGapRatio=statistics.median(p['gapRatio'] for p in pairs),
                               denseMedianGap=statistics.median(p['denseGap'] for p in pairs),
                               sampledMedianGap=statistics.median(p['sampledGap'] for p in pairs),
                               medianTimeRatio=statistics.median(p['timeRatio'] for p in pairs),
                               medianVisitRatio=statistics.median(p['visitRatio'] for p in pairs))
        t = modes['time']
        quality = t['sampledMedianGap'] <= plan['nonRegressionFactor'] * t['denseMedianGap'] + plan['nonRegressionSlack']
        tail = all(p['sampledGap'] <= plan['worstSeedFactor'] * p['denseGap'] + plan['worstSeedSlack'] for p in t['pairs'])
        comparisons.append(dict(index=index, modes=modes, nonRegressionPassed=quality, worstSeedPassed=tail))
    quality = sum(r['nonRegressionPassed'] for r in comparisons)
    ratio = statistics.median(r['modes']['time']['medianGapRatio'] for r in comparisons)
    tail = all(r['worstSeedPassed'] for r in comparisons)
    overshoot = max(pt['solveSeconds'] - pt['target'] for row in rows.values() for r in row['runs']
                    if r['mode'] == 'time' for pt in r['points'])
    clocks = overshoot <= plan['maximumOvershootSeconds']
    useful = quality >= plan['minimumQualityCases'] and ratio <= plan['maximumMedianGapRatio'] and tail and clocks
    return dict(mechanicsPassed=True, usefulnessPassed=useful, comparisons=comparisons,
                qualityCases=quality, medianEqualTimeGapRatio=ratio, worstSeedsPassed=tail,
                clockMeasurementsPassed=clocks, maximumTimeOvershoot=overshoot,
                automaticGames=False, strengthEvidence=False, nativeSpeedupEstablished=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--plan', type=Path, required=True)
    a = ap.parse_args()
    plan = json.loads(a.plan.read_text())
    assert plan['status'] == 'registered'
    with compute_slot(plan['id']) as fd:
        out = ROOT / plan['output']
        out.mkdir(exist_ok=False)
        save(out/'protocol.json', plan)
        pins = dict(plan['hashes'])
        python = (ROOT/plan['python']).resolve()
        pins[str(python.relative_to(ROOT))] = sha(python)
        def hashes(): return {p: sha(ROOT/p) for p in pins}
        actual = hashes()
        save(out/'inputs-before.json', actual)
        assert actual == pins
        save(out/'manifest.json', dict(hashes=pins, protocolSha256=sha(a.plan)))
        hw = hardware(min(plan['resources']['maxWorkers'], len(plan['cases'])), plan)
        save(out/'hardware.json', hw)
        os.sched_setaffinity(0, {c for lane in hw['lanes'] for c in lane})
        started = time.monotonic()
        failed = True
        attempts = []
        def progress(status):
            tmp = out/'progress.tmp'
            tmp.write_text(json.dumps(dict(status=status, attempts=attempts)))
            tmp.replace(out/'progress.json')
        def run(label, lane, index=None):
            target = out/label
            target.mkdir(exist_ok=False)
            cpus = hw['lanes'][lane]
            cmd = ['taskset', '-c', ','.join(map(str, cpus)), str(python), '-B',
                   str(ROOT/'benchmarks/sampled_solver/external_probe.py'), '--plan', str(a.plan.resolve()),
                   '--output', str(target)]
            cmd += ['--contracts'] if index is None else ['--index', str(index)]
            at = time.monotonic()
            killed = False
            env = dict(os.environ, OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1')
            load_before = os.getloadavg()
            with (target/'stdout.txt').open('x') as stdout, (target/'stderr.txt').open('x') as stderr:
                child = subprocess.Popen(cmd, cwd=ROOT, stdout=stdout, stderr=stderr, env=env,
                                         start_new_session=True, pass_fds=(fd,))
                try:
                    code = child.wait(timeout=plan['childSeconds'])
                except subprocess.TimeoutExpired:
                    killed = True
                    os.killpg(child.pid, signal.SIGKILL)
                    code = child.wait()
            save(target/'execution.json', dict(command=cmd, pid=child.pid, returncode=code,
                 seconds=time.monotonic()-at, timedOut=killed, lane=lane, cpus=cpus,
                 loadBefore=load_before, loadAfter=os.getloadavg()))
            assert code == 0 and not killed, label + ' failed'
            return json.loads((target/'result.json').read_text())
        try:
            progress('contracts')
            contract = run('contracts', 0)
            assert contract['passed']
            rows = {}
            progress('comparisons')
            with ThreadPoolExecutor(max_workers=len(hw['lanes'])) as pool:
                tasks = {pool.submit(run, f'case-{i}', i % len(hw['lanes']), i): i for i in range(len(plan['cases']))}
                for future in as_completed(tasks):
                    index = tasks[future]
                    try:
                        rows[index] = future.result()
                        attempts.append(dict(index=index, ok=True))
                    except BaseException as exc:
                        attempts.append(dict(index=index, ok=False, error=repr(exc)))
                    progress('comparisons')
            assert len(rows) == len(plan['cases']) and all(r['ok'] for r in attempts), 'Incomplete diagnostic; no retries'
            save(out/'gate.json', summarize(rows, plan))
            failed = False
        except BaseException as exc:
            save(out/'failure.json', dict(error=repr(exc)))
            raise
        finally:
            after = hashes()
            save(out/'inputs-after.json', after)
            provenance = after == pins
            failed = failed or not provenance
            progress('failed' if failed else 'completed')
            save(out/'terminal.json', dict(failed=failed, provenancePassed=provenance,
                 seconds=time.monotonic()-started, completedAt=datetime.now(timezone.utc).isoformat(),
                 defaultChanged=False))
            assert provenance, 'Input mutation during study'


if __name__ == '__main__': main()
