"""One compute owner; independent lanes; immutable private continuation study."""
import argparse
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot


def save(path, value):
    with path.open('x') as f: json.dump(value, f, indent=2, allow_nan=False); f.write('\n')


def sha(path):
    with path.open('rb') as f: return hashlib.file_digest(f, 'sha256').hexdigest()


def hardware(plan):
    assert os.uname().nodename == 'sketch5.csail.mit.edu'
    def cpu():
        rows = {}
        for line in Path('/proc/stat').read_text().splitlines():
            a = line.split()
            if a and a[0].startswith('cpu') and a[0][3:].isdigit():
                v = list(map(int, a[1:9])); rows[int(a[0][3:])] = (sum(v), v[3])
        return rows
    before = cpu(); time.sleep(3); after = cpu(); seen = set(); groups = {}
    for p in Path('/sys/devices/system/cpu').glob('cpu[0-9]*'):
        siblings = tuple(map(int, (p/'topology/thread_siblings_list').read_text().strip().split(',')))
        if siblings in seen: continue
        seen.add(siblings); nodes = [x.name for x in p.glob('node[0-9]*')]; assert len(nodes) == 1
        idle = sum((after[c][1]-before[c][1])/max(1, after[c][0]-before[c][0]) for c in siblings)/len(siblings)
        groups.setdefault(nodes[0], []).append((idle, siblings))
    choices = []
    for node, group in groups.items():
        group.sort(reverse=True)
        for i in range(0, len(group)-1, 2):
            a, b = group[i:i+2]; choices.append(((a[0]+b[0])/2, list(a[1]+b[1]), node))
    choices.sort(reverse=True)
    available = int(next(s.split()[1] for s in Path('/proc/meminfo').read_text().splitlines() if s.startswith('MemAvailable:')))*1024
    count = min(plan['resources']['maximumWorkers'], len(choices),
                max(0, (available-32*1024**3)//(12*1024**3)))
    assert count > 0
    lanes = [r[1] for r in choices[:count]]
    assert all(len(lane) == 4 for lane in lanes) and len(set(c for lane in lanes for c in lane)) == 4*count
    return dict(lanes=lanes, workers=count, memAvailableBytes=available, load=os.getloadavg(),
                placement=choices, gpus=0, cpuPressure=Path('/proc/pressure/cpu').read_text())


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True); a = p.parse_args()
    plan = json.loads(a.plan.read_text()); assert plan['status'] == 'registered'
    with compute_slot(plan['id']) as fd:
        out = ROOT/plan['output']; out.mkdir(exist_ok=False); save(out/'protocol.json', plan)
        pins = dict(plan['hashes']); pins.update(plan['remoteHashes'])
        python = (ROOT/plan['python']).resolve(); pins[str(python)] = sha(python)
        payload = ROOT/plan['payload']; manifest = json.loads((payload/'package-manifest.json').read_text())
        for name, spec in manifest['files'].items():
            path = payload/name; assert path.resolve().is_relative_to(payload.resolve())
            pins[str(path.relative_to(ROOT))] = spec['sha256']
        before = {name: sha(ROOT/name) for name in pins}; save(out/'inputs-before.json', before); assert before == pins
        save(out/'manifest.json', dict(hashes=pins, protocolSha256=sha(a.plan)))
        hw = hardware(plan); save(out/'hardware.json', hw); lanes = hw['lanes']
        os.sched_setaffinity(0, {c for lane in lanes for c in lane})
        admission = out/'startup-slots'; admission.mkdir()
        for i in range(2): (admission/str(i)).touch(exist_ok=False)
        attempts = []; start = time.monotonic(); failed = True

        def progress(status):
            temp = out/'progress.tmp'; temp.write_text(json.dumps(dict(status=status, attempts=attempts)))
            temp.replace(out/'progress.json')

        def run(spec, lane):
            target = out/spec['label']; target.mkdir(exist_ok=False)
            command = ['taskset', '-c', ','.join(map(str, lanes[lane])), str(python), '-B', '-u',
                str(ROOT/'benchmarks/continuation_value/worker_v3.py'), '--plan', str(a.plan.resolve()),
                '--output', str(target), '--index', str(spec['index']), '--admission', str(admission)]
            if spec['preflight']: command += ['--preflight']
            else: command += ['--action', spec['action'], '--seed', str(spec['seed'])]
            began = time.monotonic(); timedout = False; load = os.getloadavg()
            with (target/'stdout.txt').open('x') as stdout, (target/'stderr.txt').open('x') as stderr:
                proc = subprocess.Popen(command, cwd=ROOT, stdout=stdout, stderr=stderr,
                    start_new_session=True, pass_fds=(fd,),
                    env=dict(os.environ, OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1'))
                try: code = proc.wait(timeout=plan['qualificationSeconds'] if spec['preflight'] else plan['rolloutSeconds'])
                except subprocess.TimeoutExpired:
                    timedout = True; os.killpg(proc.pid, signal.SIGKILL); code = proc.wait()
                finally:
                    # Stockfish descendants must not survive a worker error.
                    try: os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError: pass
            record = dict(spec=spec, lane=lane, cpus=lanes[lane], command=command, pid=proc.pid,
                          seconds=time.monotonic()-began, returncode=code, timedOut=timedout,
                          loadBefore=load, loadAfter=os.getloadavg(), ok=code == 0 and not timedout)
            save(target/'execution.json', record)
            return record

        def stage(specs, label):
            pending = iter(specs); bad = False; completed = []
            with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
                live = {}
                def submit(lane):
                    spec = next(pending, None)
                    if spec: live[pool.submit(run, spec, lane)] = (spec, lane)
                for lane in range(len(lanes)): submit(lane)
                while live:
                    done, _ = wait(live, return_when=FIRST_COMPLETED); freed = []
                    for future in done:
                        spec, lane = live.pop(future)
                        try: row = future.result()
                        except BaseException as exc: row = dict(spec=spec, lane=lane, ok=False, error=repr(exc))
                        attempts.append(row); completed.append(row); bad |= not row['ok']; freed.append(lane)
                        progress(label)
                    if not bad:
                        for lane in sorted(freed): submit(lane)
            assert not bad and len(completed) == len(specs), label+' failed; no new admissions or rerolls'

        try:
            stage([dict(label=f'qualification-{i}', index=i, preflight=True) for i in range(len(plan['cases']))], 'qualifying')
            save(out/'qualification.json', dict(passed=True, cases=len(plan['cases'])))
            specs = []
            for i, case in enumerate(plan['cases']):
                for j, seed in enumerate(case['rolloutSeeds']):
                    for k, action in enumerate(case['actions']):
                        specs.append(dict(label=f'rollout-{i}-{j}-{k}', index=i, preflight=False, action=action, seed=seed))
            stage(specs, 'continuations')
            rows = [json.loads((out/spec['label']/'result.json').read_text()) for spec in specs]
            save(out/'collection.json', dict(passed=True, rollouts=len(rows),
                terminal=sum(not r['censored'] for r in rows), censored=sum(r['censored'] for r in rows),
                results=[dict(label=s['label'], case=r['case'], action=r['action'], seed=r['seed'],
                              result=r['result'], reason=r['reason'], censored=r['censored']) for s,r in zip(specs, rows)],
                strengthEvidence=False, modelTrained=False))
            failed = False
        except BaseException as exc:
            save(out/'failure.json', dict(error=repr(exc))); raise
        finally:
            after = {name: sha(ROOT/name) for name in pins}; save(out/'inputs-after.json', after)
            provenance = after == pins; failed |= not provenance
            progress('failed' if failed else 'completed')
            save(out/'terminal.json', dict(failed=failed, provenancePassed=provenance, seconds=time.monotonic()-start,
                completedAt=datetime.now(timezone.utc).isoformat(), defaultChanged=False))
            assert provenance


if __name__ == '__main__': main()
