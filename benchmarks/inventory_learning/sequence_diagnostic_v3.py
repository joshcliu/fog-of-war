"""Preserve both failed tracers; avoid shadowing the inventory's base tensor."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import signal
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.inventory_learning import sequence_diagnostic_v2 as previous
from benchmarks.compute_slot import compute_slot
parent=previous.parent


class ConstraintTrace:
    def __init__(self,constraint,decoder):
        self._constraint,self._decoder=constraint,decoder
        self.allowed_trace,self.parent_trace=[],[]
        # The V2 proxy called its wrapped object `base`, shadowing the actual
        # InventoryConstraints.base count tensor. All protocol fields delegate.
        for name in ('base','parent','facts','known','hidden','hidden_total'):
            if hasattr(constraint,name):assert getattr(self,name) is getattr(constraint,name)

    def __getattr__(self,name):
        return getattr(self._constraint,name)

    def allowed(self,index,*args):
        mask=self._constraint.allowed(index,*args)
        assert index==len(self.allowed_trace)
        broader=(self._constraint.parent.allowed(index,args[0].sum(-1),args[0][:,6])
                 if self._decoder=='inventory' else mask)
        assert not (mask & ~broader).any()
        self.allowed_trace.append(mask.cpu().numpy().copy())
        self.parent_trace.append(broader.cpu().numpy().copy())
        return mask


def preflight(plan):
    index=parent.read(ROOT/plan['index']);game=next(x for x in index['games'] if x['id']==plan['games'][0]['id'])
    item=game['streams'][0]
    with parent.np.load(ROOT/item['path'],allow_pickle=False) as raw:
        stream={k:raw[k] for k in raw.files}
    stream['side']=item['side'];position=parent.context_indices(stream)[0];ply=int(stream['decisions'][position])
    fact=parent.facts_from_private(stream,item['side'],[ply])[0]
    checked=[]
    for config in plan['models'][:3]:
        model=parent.JointBelief().eval()
        model.load_state_dict(parent.torch.load(ROOT/config['checkpoint'],map_location='cpu',weights_only=True)['state'])
        a=previous.generate(model,stream['features'][:ply+1],fact,config['decoder'],plan['samplingSeed']+1,4,True)
        b=previous.generate(model,stream['features'][:ply+1],fact,config['decoder'],plan['samplingSeed']+1,4,False)
        assert parent.np.array_equal(a[0],b[0]) and parent.np.array_equal(a[1],b[1])
        checked.append(config['name'])
    return dict(passed=True,configs=checked,drawsPerConfiguration=4,scoreInspected=False)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);args=p.parse_args()
    plan=parent.read(args.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False);started=time.monotonic()
    def timeout(*_):raise TimeoutError('Sequence diagnostic wall budget')
    signal.signal(signal.SIGALRM,timeout)
    previous.ConstraintTrace=ConstraintTrace
    parent.generate=previous.generate
    try:
        with compute_slot(plan['id']):
            signal.alarm(plan['resources']['wallSeconds'])
            for path,digest in plan['hashes'].items():assert parent.sha(ROOT/path)==digest,path
            parent.save(out/'protocol.json',plan)
            parent.setup();parent.save(out/'preflight.json',preflight(plan))
            result=parent.run(plan,out)
            for path,digest in plan['hashes'].items():assert parent.sha(ROOT/path)==digest,path
            result.update(checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-started,
                          runtime='private-field read-only constraint proxy',preservedFailures=plan['preservedFailures'])
            parent.save(out/'review.json',result)
            print(parent.json.dumps({k:v for k,v in result.items() if k!='models'},indent=2))
    except BaseException as error:
        parent.save(out/'failure.json',dict(error=repr(error),seconds=time.monotonic()-started));raise
