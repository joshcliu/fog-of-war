"""One source/compute owner for qualified parallel private-belief collection."""
import argparse
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from datetime import datetime, timezone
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
from benchmarks.continuation_value.study_v3 import hardware, save, sha


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True); a = p.parse_args()
    plan = json.loads(a.plan.read_text()); assert plan['status'] == 'registered'
    with compute_slot(plan['id']) as fd:
        out = ROOT/plan['output']; out.mkdir(exist_ok=False); save(out/'protocol.json', plan)
        pins = dict(plan['hashes']); pins.update(plan['remoteHashes'])
        python = ROOT/plan['python']; pins[str(python.resolve())] = sha(python)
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
        attempts = []; started = time.monotonic(); failed = True

        def progress(status):
            temp = out/'progress.tmp'
            temp.write_text(json.dumps(dict(status=status, attempts=attempts,
                seconds=time.monotonic()-started, at=datetime.now(timezone.utc).isoformat())))
            temp.replace(out/'progress.json')

        def run(stage, index, lane):
            spec = plan[stage][index]; target = out/(stage+'-'+spec['id']); target.mkdir(exist_ok=False)
            script = 'qualification_buffered_v2.py' if stage == 'qualification' else 'match_buffered_v2.py'
            command = ['taskset', '-c', ','.join(map(str, lanes[lane])), str(python), '-B',
                       str(ROOT/'benchmarks/misty_thp/launch.py'), '--mode', 'off', '--',
                       str(python), '-B', '-u', str(ROOT/'benchmarks/belief_value'/script), '--plan', str(a.plan.resolve()),
                       '--output', str(target), '--index', str(index)]
            if stage != 'qualification': command += ['--stage', stage]
            begin = time.monotonic(); timedout = False; load = os.getloadavg()
            with (target/'stdout.txt').open('x') as stdout, (target/'stderr.txt').open('x') as stderr:
                proc = subprocess.Popen(command, cwd=ROOT, stdout=stdout, stderr=stderr,
                    start_new_session=True, pass_fds=(fd,),
                    env=dict(os.environ, OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1'))
                try: code = proc.wait(timeout=plan['qualificationSeconds'] if stage == 'qualification' else plan['gameSeconds'])
                except subprocess.TimeoutExpired:
                    timedout = True
                    # Discover descendants while our worker is still alive.
                    # Never signal historical PIDs from replay logs.
                    raw = subprocess.check_output(['ps', '-axo', 'pid=,ppid=,pgid='], text=True)
                    table = {int(p): (int(parent), int(group)) for p, parent, group
                             in (line.split() for line in raw.splitlines())}
                    owned = {proc.pid}
                    while True:
                        more = {pid for pid, (parent, _) in table.items() if parent in owned}
                        if more <= owned: break
                        owned |= more
                    groups = {table[pid][1] for pid in owned if pid in table}
                    assert groups <= owned, 'Unexpected shared process group'
                    for group in sorted(groups, key=lambda g: g == proc.pid):
                        try: os.killpg(group, signal.SIGKILL)
                        except ProcessLookupError: pass
                    code = proc.wait()
                finally:
                    # Normal referee exits close its separately owned bots.
                    try: os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError: pass
            record = dict(stage=stage, spec=spec, index=index, lane=lane, cpus=lanes[lane], command=command,
                pid=proc.pid, seconds=time.monotonic()-begin, returncode=code, timedOut=timedout,
                loadBefore=load, loadAfter=os.getloadavg(), ok=code == 0 and not timedout,
                directory=str(target.relative_to(ROOT)))
            save(target/'execution.json', record); return record

        def stage(name):
            pending = iter(range(len(plan[name]))); bad = False; completed = []
            with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
                live = {}
                def submit(lane):
                    index = next(pending, None)
                    if index is not None: live[pool.submit(run, name, index, lane)] = (index, lane)
                for lane in range(len(lanes)): submit(lane)
                while live:
                    done, _ = wait(live, return_when=FIRST_COMPLETED); freed = []
                    for future in done:
                        index, lane = live.pop(future)
                        try: row = future.result()
                        except BaseException as exc: row = dict(stage=name, index=index, lane=lane, ok=False, error=repr(exc))
                        attempts.append(row); completed.append(row); bad |= not row['ok']; freed.append(lane)
                        progress(name)
                    if not bad:
                        for lane in sorted(freed): submit(lane)
            assert not bad and len(completed) == len(plan[name]), name+' failed; no new admissions or rerolls'
            save(out/(name+'-completed.json'), dict(passed=True, attempts=len(completed)))

        try:
            subprocess.run([str(python), '-B', str(ROOT/'benchmarks/belief_value/buffer_contracts.py'),
                            '--output', str(out/'storage-contracts.json')], cwd=ROOT, check=True)
            subprocess.run([str(python), '-B', str(ROOT/'benchmarks/belief_value/shutdown_contract.py'),
                            '--output', str(out/'shutdown-contract.json')], cwd=ROOT, check=True)
            for name in ('qualification', 'smoke'): stage(name)
            summaries = [json.loads((ROOT/r['directory']/'summary.json').read_text())
                         for r in attempts if r['stage'] == 'smoke']
            censored = sum(s['censored'] for s in summaries)
            assert len(summaries) == 24, 'Incomplete buffer safety qualification'
            from benchmarks.continual_search.startup_admission import audit
            startup = audit(sorted(out.glob('*/startup-admission.jsonl')), 2)
            save(out/'startup-audit.json', startup)
            save(out/'buffer-qualification.json', dict(passed=True, games=len(summaries), censored=censored,
                families=len({s['family'] for s in summaries}), results=summaries,
                modelTrained=False, strengthEvidence=False, corpusCollectionLaunched=False))
            failed = False
        except BaseException as exc:
            save(out/'failure.json', dict(error=repr(exc))); raise
        finally:
            after = {name: sha(ROOT/name) for name in pins}; save(out/'inputs-after.json', after)
            provenance = after == pins; failed |= not provenance
            progress('failed' if failed else 'completed')
            save(out/'terminal.json', dict(failed=failed, provenancePassed=provenance,
                seconds=time.monotonic()-started, completedAt=datetime.now(timezone.utc).isoformat(), defaultChanged=False))
            assert provenance


if __name__ == '__main__': main()
