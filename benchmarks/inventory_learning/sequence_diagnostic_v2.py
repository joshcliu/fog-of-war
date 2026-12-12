"""Read-only tracing proxy; preserve V1's frozen-dataclass harness failure."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import signal
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.inventory_learning import sequence_diagnostic as parent
from benchmarks.compute_slot import compute_slot
np,torch=parent.np,parent.torch


class ConstraintTrace:
    """Delegate state and validation unchanged; record only sampling masks."""
    def __init__(self,base,decoder):
        self.base,self.decoder=base,decoder
        self.allowed_trace,self.parent_trace=[],[]

    def __getattr__(self,name):
        return getattr(self.base,name)

    def allowed(self,index,*args):
        mask=self.base.allowed(index,*args)
        assert index==len(self.allowed_trace)
        broader=(self.base.parent.allowed(index,args[0].sum(-1),args[0][:,6])
                 if self.decoder=='inventory' else mask)
        assert not (mask & ~broader).any()
        self.allowed_trace.append(mask.cpu().numpy().copy())
        self.parent_trace.append(broader.cpu().numpy().copy())
        return mask


@torch.no_grad()
def generate(model,features,fact,decoder,seed,count,record):
    tensor=torch.tensor(features,dtype=torch.float32)[:,None]
    h,z=model.sequence(tensor)
    current=tensor[-1].expand(count,-1,-1,-1)
    h,z=h[-1].expand(count,-1),z[-1].expand(count,-1,-1)
    base=(parent.InventoryConstraints(current,[fact]*count) if decoder=='inventory'
          else parent.Constraints.from_private(current,[fact.enemy_total]*count))
    constraint=ConstraintTrace(base,decoder) if record else base
    logits=[];hook=None
    if record:
        hook=model.output.register_forward_hook(lambda _module,_args,out:logits.append(out.detach().cpu().numpy().copy()))
    try:
        generator=torch.Generator().manual_seed(seed)
        if decoder=='inventory':tokens,ll=parent.sample(model,h,z,constraint,generator=generator)
        else:tokens,ll=model.sample(h,z,constraint,generator=generator)
    finally:
        if hook is not None:hook.remove()
    if not record:return tokens.numpy(),ll.numpy(),None
    assert len(constraint.allowed_trace)==len(constraint.parent_trace)==len(logits)==64
    return tokens.numpy(),ll.numpy(),dict(allowed=np.stack(constraint.allowed_trace,1),
        parent=np.stack(constraint.parent_trace,1),logits=np.stack(logits,1))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);args=p.parse_args()
    plan=parent.read(args.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False);started=time.monotonic()
    def timeout(*_):raise TimeoutError('Sequence diagnostic wall budget')
    signal.signal(signal.SIGALRM,timeout)
    parent.generate=generate
    try:
        with compute_slot(plan['id']):
            signal.alarm(plan['resources']['wallSeconds'])
            for path,digest in plan['hashes'].items():assert parent.sha(ROOT/path)==digest,path
            parent.save(out/'protocol.json',plan)
            result=parent.run(plan,out)
            for path,digest in plan['hashes'].items():assert parent.sha(ROOT/path)==digest,path
            result.update(checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-started,
                          runtime='read-only constraint proxy',preservedFailure=plan['preservedFailure'])
            parent.save(out/'review.json',result)
            print(parent.json.dumps({k:v for k,v in result.items() if k!='models'},indent=2))
    except BaseException as error:
        parent.save(out/'failure.json',dict(error=repr(error),seconds=time.monotonic()-started));raise
