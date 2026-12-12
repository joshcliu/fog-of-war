"""One-time Torch configuration for preflight plus the immutable main audit."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import signal
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.inventory_learning import sequence_diagnostic as base
from benchmarks.inventory_learning import sequence_diagnostic_v2 as sampler
from benchmarks.inventory_learning import sequence_diagnostic_v3 as proxy
from benchmarks.compute_slot import compute_slot


def setup_once(original):
    configured=False
    def configure():
        nonlocal configured
        if not configured:
            original();configured=True
        assert base.torch.get_num_threads()==1
        assert base.torch.get_num_interop_threads()==1
        assert base.torch.are_deterministic_algorithms_enabled()
        assert not base.torch.backends.cudnn.benchmark
        assert not base.torch.backends.cuda.matmul.allow_tf32
        assert not base.torch.backends.cudnn.allow_tf32
    return configure


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);args=p.parse_args()
    plan=base.read(args.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False);started=time.monotonic()
    def timeout(*_):raise TimeoutError('Sequence diagnostic wall budget')
    signal.signal(signal.SIGALRM,timeout)
    sampler.ConstraintTrace=proxy.ConstraintTrace
    base.generate=sampler.generate
    base.setup=setup_once(base.setup)
    try:
        with compute_slot(plan['id']):
            signal.alarm(plan['resources']['wallSeconds'])
            for path,digest in plan['hashes'].items():assert base.sha(ROOT/path)==digest,path
            base.save(out/'protocol.json',plan)
            base.setup();base.save(out/'preflight.json',proxy.preflight(plan))
            result=base.run(plan,out)
            for path,digest in plan['hashes'].items():assert base.sha(ROOT/path)==digest,path
            result.update(checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-started,
                          runtime='private-field read-only proxy; single Torch setup',preservedFailures=plan['preservedFailures'])
            base.save(out/'review.json',result)
            print(base.json.dumps({k:v for k,v in result.items() if k!='models'},indent=2))
    except BaseException as error:
        base.save(out/'failure.json',dict(error=repr(error),seconds=time.monotonic()-started));raise
