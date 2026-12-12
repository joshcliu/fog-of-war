"""Synthetic CPU/CUDA equivalence, before any outcome model fitting."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.belief_value.data import read, save, sha


def probe(plan, output):
    import torch
    from benchmarks.belief_value.model import Critic as Original
    from benchmarks.belief_value.model_v2 import Critic, contracts
    torch.set_num_threads(1); torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.backends.cudnn.benchmark = False
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    torch.manual_seed(plan['contractSeed'])
    assert torch.cuda.is_available() and torch.cuda.device_count() == 1
    torch.cuda.set_per_process_memory_fraction(.08, 0)
    # Confirm the documented obstruction in the frozen implementation.
    original_error = None
    try:
        z = torch.randn(2, 8, 8, 8, device='cuda', requires_grad=True)
        torch.nn.AdaptiveAvgPool2d((4, 4))(z).sum().backward()
    except RuntimeError as error:
        original_error = str(error)
    assert original_error and 'deterministic' in original_error.lower()
    cpu_contracts = contracts(plan['contractSeed'])
    context = torch.randn(2, 29, 8, 8)
    numeric = torch.randn(2, 32)
    pieces = torch.randint(0, 13, (2, 256, 64), dtype=torch.uint8)
    attributes = torch.zeros(2, 256, 3, dtype=torch.uint8)
    mask = torch.ones(2, 256, dtype=torch.bool); mask[1] = False
    inputs = (context, numeric, pieces, attributes, mask)
    reports = []
    for arm in ('calibration', 'history', 'marginal', 'joint'):
        original = Original(arm); repaired = Critic(arm)
        repaired.load_state_dict(original.state_dict())
        old_value = original(*inputs); new_value = repaired(*inputs)
        assert torch.allclose(old_value, new_value, rtol=1e-6, atol=1e-7)
        old_value.sum().backward(); new_value.sum().backward()
        for a, b in zip(original.parameters(), repaired.parameters()):
            assert torch.isfinite(b.grad).all()
            assert torch.allclose(a.grad, b.grad, rtol=1e-5, atol=1e-7)
        gpu = Critic(arm).to('cuda'); gpu.load_state_dict(repaired.state_dict())
        gpu_value = gpu(*(x.to('cuda') for x in inputs)); gpu_value.sum().backward()
        assert torch.allclose(new_value.detach(), gpu_value.detach().cpu(), rtol=1e-4, atol=1e-5)
        maximum = 0.
        for a, b in zip(repaired.parameters(), gpu.parameters()):
            assert torch.isfinite(b.grad).all()
            delta = float((a.grad - b.grad.cpu()).abs().max()); maximum = max(maximum, delta)
            assert torch.allclose(a.grad, b.grad.cpu(), rtol=1e-4, atol=1e-5)
        reports.append(dict(arm=arm, parameters=sum(p.numel() for p in repaired.parameters()),
                            equivalentCpuOutputsAndGradients=True, finiteGpuGradients=True,
                            maximumCpuGpuGradientDifference=maximum))
    torch.cuda.synchronize()
    save(output / 'probe.json', dict(passed=True, cpuContracts=cpu_contracts,
        originalGpuError=original_error, arms=reports, fixedInputShape=[8, 8],
        gpuName=torch.cuda.get_device_name(), peakGpuBytes=torch.cuda.max_memory_allocated(),
        torch=torch.__version__, fitsStarted=0, labelsRead=False))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--probe', action='store_true')
    args = parser.parse_args(); plan = read(args.plan)
    output = ROOT / plan['output']
    if args.probe:
        probe(plan, output); return
    with compute_slot(plan['id']):
        os.sched_setaffinity(0, set(plan['resources']['cpus']))
        output.mkdir(exist_ok=False); save(output / 'protocol.json', plan)
        pins = dict(plan['hashes']); pins.update(plan['remoteHashes'])
        before = {n: sha(ROOT / n) for n in pins}
        save(output / 'inputs-before.json', before); assert before == pins
        failed = True
        try:
            from benchmarks.belief_value.model_study_v3 import devices
            available = devices(); assert available['available'], 'No unused GPU for qualification'
            gpu = available['available'][0]
            save(output / 'hardware.json', dict(gpuUuid=gpu, selection=available,
                 cpus=sorted(os.sched_getaffinity(0)), workerGpuMemoryFraction=.08))
            command = [str(ROOT / plan['python']), '-B', '-u', str(Path(__file__).resolve()),
                       '--plan', str(args.plan.resolve()), '--probe']
            env = dict(os.environ, CUDA_VISIBLE_DEVICES=gpu, CUBLAS_WORKSPACE_CONFIG=':4096:8',
                       OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1')
            run = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
            save(output / 'execution.json', dict(command=command, returncode=run.returncode,
                 stdout=run.stdout, stderr=run.stderr))
            assert run.returncode == 0, run.stderr
            assert read(output / 'probe.json')['passed']
            failed = False
        except BaseException as error:
            save(output / 'failure.json', dict(error=repr(error))); raise
        finally:
            after = {n: sha(ROOT / n) for n in pins}
            save(output / 'inputs-after.json', after)
            save(output / 'terminal.json', dict(failed=failed or after != pins,
                                               provenancePassed=after == pins))
            assert after == pins


if __name__ == '__main__':
    main()
