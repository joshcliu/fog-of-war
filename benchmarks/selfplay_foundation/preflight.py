"""Registered Sketch5 foundation validation, not a learning/strength run."""
import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def save(path, data):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data, indent=2)+'\n')
    temp.replace(path)


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    a = p.parse_args(); plan = json.loads(a.plan.read_text())
    if os.uname().nodename != 'sketch5.csail.mit.edu' or os.environ.get('FOW_GPU_PILOT') != '1':
        raise RuntimeError('Use remote GPU worker with parent-owned source/compute locks')
    for name in ('.compute-slot.lock', '.source-slot.lock'):
        with (ROOT/'results'/name).open('a+') as lock:
            try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError: pass
            else: raise RuntimeError('Required parent lock absent: '+name)
    out = ROOT/plan['output']; out.mkdir(exist_ok=False)
    save(out/'protocol.json', plan)
    started = time.monotonic()
    progress = dict(status='initializing', startedAt=datetime.now(timezone.utc).isoformat(),
                    pid=os.getpid(), training=False, strengthEvidence=False, stages=[])
    def checkpoint(status):
        progress.update(status=status, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out/'progress.json', progress)
    def verify():
        for name, expected in plan['hashes'].items():
            if sha(ROOT/name) != expected: raise ValueError('Source changed: '+name)
    def command(argv, label, timeout):
        with (out/(label+'.stdout')).open('x') as stdout, (out/(label+'.stderr')).open('x') as stderr:
            t = time.monotonic()
            result = subprocess.run(argv, cwd=ROOT, stdout=stdout, stderr=stderr, timeout=timeout)
        progress['stages'].append(dict(label=label, returncode=result.returncode, seconds=time.monotonic()-t))
        checkpoint(label+' completed')
        if result.returncode: raise RuntimeError(label+' failed; preserve output and stop')
    try:
        verify()
        previous = ROOT/plan['precedingStudy']['output']
        previous_progress = json.loads((previous/'progress.json').read_text())
        previous_gate = json.loads((previous/'gate.json').read_text())
        previous_state = json.loads((ROOT/'results/remote-jobs'/plan['precedingStudy']['jobId']/'state.json').read_text())
        if previous_state.get('status') not in ('completed', 'failed'):
            raise RuntimeError('Preceding timed study has not terminated')
        save(out/'preceding-study.json', dict(progressSha256=sha(previous/'progress.json'),
             gateSha256=sha(previous/'gate.json'), completedGames=len(previous_progress['games']),
             passed=previous_gate.get('passed'), independentNewArchitecture=True))
        if os.environ.get('CUDA_VISIBLE_DEVICES') != plan['resources']['gpuUuid']:
            raise ValueError('Wrong allocated GPU')
        if sorted(os.sched_getaffinity(0)) != plan['resources']['cpuAffinity']:
            raise ValueError('Unexpected CPU affinity')
        runtime = ROOT/plan['runtime']['freezeFile']
        if sha(runtime) != plan['runtime']['freezeSha256']: raise ValueError('Runtime manifest changed')
        frozen = subprocess.check_output([str(ROOT/'.tools/bin/uv'), 'pip', 'freeze', '--python', sys.executable], text=True)
        if frozen != runtime.read_text(): raise ValueError('Existing pinned training environment changed')
        (out/'environment.txt').write_text(frozen)
        command([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-p',
                 'test_selfplay_foundation.py', '-v'], 'contracts', 300)
        import numpy as np
        import torch
        from research.selfplay.collect import Collector
        from research.selfplay.model import Policy
        from research.selfplay.private import pad_actions
        from research.selfplay.environment import Environment
        torch.set_num_threads(1)
        torch.backends.cuda.matmul.allow_tf32 = False
        torch.backends.cudnn.allow_tf32 = False
        torch.backends.cudnn.benchmark = False
        torch.set_float32_matmul_precision('highest')
        if not torch.cuda.is_available(): raise ValueError('Registered CUDA unavailable')
        torch.cuda.set_per_process_memory_fraction(8*1024**3/torch.cuda.get_device_properties(0).total_memory)
        torch.manual_seed(plan['modelSeed'])
        cpu = Policy().eval(); gpu = Policy().cuda().eval(); gpu.load_state_dict(cpu.state_dict())
        torch.save({'state':cpu.state_dict(), 'trainingUpdates':0}, out/'untrained.pt')
        env = Environment(); ch = cpu.initial_state(2); gh = gpu.initial_state(2)
        rng = np.random.default_rng(plan['paritySeed']); max_logprob = 0.; max_value = 0.; max_hidden = 0.
        with torch.no_grad():
            for _ in range(plan['parityDecisions']):
                events = [env.events[s] for s in (True, False)]
                x = torch.from_numpy(np.stack([e.features for e in events]))
                ch, cs = cpu.observe(x, ch); gh, gs = gpu.observe(x.cuda(), gh)
                max_hidden = max(max_hidden, float((ch-gh.cpu()).abs().max()))
                i = 0 if env.side_to_move else 1
                actions, mask = pad_actions([events[i]])
                ca, cm = torch.from_numpy(actions), torch.from_numpy(mask)
                cl, cv = cpu.decision(ch[i:i+1], cs[i:i+1], ca, cm)
                gl, gv = gpu.decision(gh[i:i+1], gs[i:i+1], ca.cuda(), cm.cuda())
                max_logprob = max(max_logprob, float((cl.log_softmax(-1)-gl.log_softmax(-1).cpu()).abs().max()))
                max_value = max(max_value, float((cv-gv.cpu()).abs().max()))
                env.step(events[i].moves[int(rng.integers(len(events[i].moves)))])
                if env.terminal:
                    env = Environment(); ch = cpu.initial_state(2); gh = gpu.initial_state(2)
        parity = dict(maxLogprobError=max_logprob, maxValueError=max_value, maxHiddenError=max_hidden,
                      decisions=plan['parityDecisions'], tolerance=plan['parityTolerance'])
        save(out/'cpu-gpu-parity.json', parity)
        if max(max_logprob,max_value,max_hidden) > plan['parityTolerance']: raise ValueError('CPU/GPU parity failed')
        checkpoint('CPU/GPU parity passed; simulator throughput')
        simulations = []
        # Same eight independent streams under each lane count; rotation limits
        # order effects. Seeds here are diagnostic and excluded from training.
        for repetition, order in enumerate(plan['workerOrders']):
            for workers in order:
                prefix = f'workers-{workers}-repeat-{repetition}'
                folder = out/prefix; folder.mkdir()
                begin = time.monotonic()
                for offset in range(0, 8, workers):
                    children, handles = [], []
                    try:
                        for lane in range(workers):
                            stream = offset+lane
                            target = folder/f'stream-{stream}.json'
                            log = (folder/f'stream-{stream}.log').open('x'); handles.append(log)
                            argv = [sys.executable, 'benchmarks/selfplay_foundation/sim_probe.py',
                                    '--seed', str(plan['simulationSeedStart']+stream),
                                    '--steps', str(plan['stepsPerStream']), '--cpu', str(120+lane),
                                    '--output', str(target)]
                            children.append(subprocess.Popen(argv,cwd=ROOT,stdout=log,stderr=log))
                        for child in children:
                            if child.wait(timeout=180): raise RuntimeError('Simulator probe failed')
                    finally:
                        for child in children:
                            if child.poll() is None: child.kill(); child.wait()
                        for handle in handles: handle.close()
                elapsed = time.monotonic()-begin
                rows = [json.loads((folder/f'stream-{i}.json').read_text()) for i in range(8)]
                report = dict(workers=workers, repetition=repetition, wallSeconds=elapsed,
                              transitions=8*plan['stepsPerStream'], streams=rows)
                if simulations:
                    for row, ref in zip(rows, simulations[0]['streams']):
                        if row['traceSha256'] != ref['traceSha256']: raise ValueError('Fixed-work stream differs')
                simulations.append(report); save(out/'simulator-throughput.json', simulations)
                checkpoint(prefix+' completed')
                if time.monotonic()-started > plan['wallSeconds']: raise TimeoutError('Registered wall budget')
        checkpoint('Frozen-policy batched rollout throughput')
        rollout_reports = []
        for batch in plan['policyBatches']:
            collector = Collector(gpu, batch, plan['rolloutSeedStart']+batch, 'cuda')
            torch.cuda.synchronize(); begin=time.monotonic()
            decisions, completed = collector.chunk(plan['policyPliesPerEnvironment'])
            torch.cuda.synchronize(); elapsed=time.monotonic()-begin
            report = dict(batch=batch, seconds=elapsed, decisions=len(decisions), completedGames=len(completed),
                          transitionsPerSecond=len(decisions)/elapsed,
                          unfinishedGames=sum(bool(e.moves) for e in collector.envs),
                          unfinishedNotDraws=True, trainingUpdates=0)
            if not all(np.isfinite(r.logprob) and np.isfinite(r.value) for r in decisions):
                raise ValueError('Nonfinite rollout outputs')
            save(out/f'rollout-{batch}-audit.json', {'games':completed, 'report':report})
            rollout_reports.append(report); save(out/'policy-throughput.json', rollout_reports)
            checkpoint(f'rollout batch{batch} completed')
        # Deployment is CPU inference. Measure repeated real private decision input.
        event = Environment().events[True]; actions, mask = pad_actions([event])
        x = torch.from_numpy(np.stack([event.features])); ca, cm = torch.from_numpy(actions), torch.from_numpy(mask)
        with torch.no_grad():
            cpu.observe(x, cpu.initial_state(1))
            latency=[]
            for _ in range(256):
                t=time.perf_counter(); h, s=cpu.observe(x,cpu.initial_state(1)); cpu.decision(h,s,ca,cm)
                latency.append(time.perf_counter()-t)
        save(out/'cpu-inference.json', dict(samples=len(latency), medianSeconds=float(np.median(latency)),
            p95Seconds=float(np.percentile(latency,95)), maxSeconds=max(latency), threads=1,
            source='Initial private history only; not a whole-game latency guarantee'))
        verify()
        gate = dict(passed=True, correctnessOnly=True, training=False, strengthEvidence=False,
                    modelSha256=sha(out/'untrained.pt'), elapsedSeconds=time.monotonic()-started,
                    gpu=torch.cuda.get_device_name(0), torchVersion=torch.__version__,
                    maxGpuAllocatorBytes=torch.cuda.max_memory_allocated(), parity=parity)
        if gate['elapsedSeconds'] > plan['wallSeconds']: raise TimeoutError('Registered wall budget')
        save(out/'gate.json', gate); checkpoint('completed foundation validation; no training or strength games launched')
    except BaseException as error:
        progress['error']=repr(error); checkpoint('failed; preserve all evidence; no automatic rerun')
        save(out/'gate.json', dict(passed=False, error=repr(error), training=False, strengthEvidence=False))
        raise


if __name__ == '__main__': main()
