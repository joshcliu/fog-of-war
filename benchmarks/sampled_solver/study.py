"""Parent-owned parallel fixed-game diagnostic, with no playing engines."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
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


def save(p, x):
    with p.open('x') as f: json.dump(x, f, indent=2); f.write('\n')


def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()


def hardware(count, plan):
    assert os.uname().nodename == 'sketch5.csail.mit.edu'
    def cpu():
        result = {}
        for line in Path('/proc/stat').read_text().splitlines():
            a = line.split()
            if a and a[0].startswith('cpu') and a[0][3:].isdigit():
                v = list(map(int, a[1:9])); result[int(a[0][3:])] = (sum(v), v[3])
        return result
    before = cpu(); time.sleep(3); after = cpu(); seen = set(); choices = []
    for p in Path('/sys/devices/system/cpu').glob('cpu[0-9]*'):
        siblings = tuple(map(int, (p/'topology/thread_siblings_list').read_text().strip().split(',')))
        if siblings in seen: continue
        seen.add(siblings)
        idle = sum((after[c][1]-before[c][1]) / max(1, after[c][0]-before[c][0]) for c in siblings)/len(siblings)
        choices.append((idle, siblings))
    choices.sort(key=lambda x: (-x[0], x[1]))
    mem = int(next(s.split()[1] for s in Path('/proc/meminfo').read_text().splitlines() if s.startswith('MemAvailable:'))) * 1024
    needed = (plan['resources']['reserveGiB'] + count*plan['resources']['workerMemoryGiB'])*1024**3
    assert mem >= needed and len(choices) >= count, 'Insufficient resources; do not oversubscribe'
    # One physical core per single-threaded Python worker; pin both SMT siblings.
    lanes = [list(c[1]) for c in choices[:count]]
    assert len({c for lane in lanes for c in lane}) == sum(map(len, lanes))
    return dict(lanes=lanes,memAvailableBytes=mem,loadAverage=os.getloadavg(),gpus=0,
                idleSamples=[dict(idle=x[0],siblings=x[1]) for x in choices],
                cpuPressure=Path('/proc/pressure/cpu').read_text(),
                actualWorkers=count,threadsPerWorker=1)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--plan', type=Path, required=True); a = ap.parse_args()
    plan = json.loads(a.plan.read_text()); assert plan['status'] == 'registered'
    with compute_slot(plan['id']) as fd:
        out = ROOT/plan['output']; out.mkdir(exist_ok=False); save(out/'protocol.json', plan)
        pins = dict(plan['hashes']); python = (ROOT/plan['python']).resolve()
        pins[str(python.relative_to(ROOT))] = sha(python)
        def verify():
            actual = {p: sha(ROOT/p) for p in pins}; assert actual == pins; return actual
        save(out/'inputs-before.json', verify()); save(out/'manifest.json', dict(hashes=pins,protocolSha256=sha(a.plan)))
        hw = hardware(len(plan['cases']), plan); save(out/'hardware.json', hw)
        os.sched_setaffinity(0, {c for lane in hw['lanes'] for c in lane})
        started = time.monotonic(); failed = True; attempts = []
        def run(label, lane, index=None):
            target = out/label; target.mkdir(exist_ok=False)
            cmd = ['taskset', '-c', ','.join(map(str,hw['lanes'][lane])), str(python), '-B',
                   str(ROOT/'benchmarks/sampled_solver/probe.py'), '--plan', str(a.plan.resolve()), '--output', str(target)]
            cmd += ['--contracts'] if index is None else ['--index', str(index)]
            at = time.monotonic(); killed = False
            with (target/'stdout.txt').open('x') as stdout, (target/'stderr.txt').open('x') as stderr:
                child = subprocess.Popen(cmd,cwd=ROOT,stdout=stdout,stderr=stderr,start_new_session=True,pass_fds=(fd,))
                try: code = child.wait(timeout=plan['childSeconds'])
                except subprocess.TimeoutExpired:
                    killed = True; os.killpg(child.pid, signal.SIGKILL); code = child.wait()
            save(target/'execution.json',dict(command=cmd,pid=child.pid,returncode=code,
                                             seconds=time.monotonic()-at,timedOut=killed,lane=lane,cpus=hw['lanes'][lane]))
            assert code == 0 and not killed, label + ' failed'
            return json.loads((target/'result.json').read_text())
        try:
            contracts = run('contracts',0); assert contracts['passed']
            with ThreadPoolExecutor(max_workers=len(hw['lanes'])) as pool:
                tasks = {pool.submit(run,f'case-{i}',i,i):i for i in range(len(plan['cases']))}
                rows = {}
                for future in as_completed(tasks):
                    index = tasks[future]
                    try:
                        rows[index] = future.result(); attempts.append(dict(index=index,ok=True))
                    except BaseException as exc:
                        attempts.append(dict(index=index,ok=False,error=repr(exc)))
                    # Atomic mutable progress; result and source artifacts exclusive.
                    tmp = out/'progress.tmp'; tmp.write_text(json.dumps(dict(status='running',attempts=attempts)))
                    tmp.replace(out/'progress.json')
            assert len(rows) == len(plan['cases']) and all(x['ok'] for x in attempts), 'Incomplete diagnostic; no retries'
            comparisons = []
            for index, row in sorted(rows.items()):
                dense = row['runs'][0]['points'][-1]; sampled = [r['points'][-1] for r in row['runs'][1:]]
                gap = statistics.median(r['gap'] for r in sampled)
                ratio = statistics.median(r['solveSeconds'] for r in sampled) / dense['solveSeconds']
                comparisons.append(dict(index=index,denseGap=dense['gap'],sampledMedianGap=gap,
                                        sampledMaximumGap=max(r['gap'] for r in sampled),timeRatio=ratio,
                                        qualityPassed=gap <= dense['gap']+plan['qualityTolerance']))
            quality = sum(r['qualityPassed'] for r in comparisons)
            ratio = statistics.median(r['timeRatio'] for r in comparisons)
            useful = quality >= plan['minimumQualityCases'] and ratio <= plan['maximumMedianTimeRatio']
            save(out/'gate.json',dict(mechanicsPassed=True,usefulnessPassed=useful,comparisons=comparisons,
                                     qualityCases=quality,medianTimeRatio=ratio,automaticGames=False,
                                     nativeSpeedupEstablished=False,strengthEvidence=False))
            failed = False
        except BaseException as exc:
            save(out/'failure.json',dict(error=repr(exc))); raise
        finally:
            save(out/'inputs-after.json',verify())
            save(out/'terminal.json',dict(failed=failed,seconds=time.monotonic()-started,
                                         completedAt=datetime.now(timezone.utc).isoformat(),defaultChanged=False))


if __name__ == '__main__': main()
