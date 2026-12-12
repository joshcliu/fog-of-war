"""CPU-only causality/label contracts; no model fitting or native bot execution."""
import argparse
import copy
import fcntl
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.private_teacher.fit import stream,batch,predict,write
from research.selfplay.model import Policy
from research.selfplay.sequence_batched import sequence_batched


def run():
    torch.set_num_threads(1);torch.manual_seed(2111290001)
    source=ROOT/'results/local-private-teacher-contracts-2026-11-14-v1/0'
    raw=json.loads((source/'white-private.json').read_text())
    row=stream(raw,'*');assert row is not None and row['value'] is None
    model=Policy();b=batch([row],'cpu');logits,value=predict(model,b)
    assert torch.isfinite(logits[b['mask']]).all() and torch.isneginf(logits[~b['mask']]).all()
    with torch.no_grad():
        reference=model.sequence(b['features']);fast=sequence_batched(model,b['features'])
        assert all(torch.allclose(a,z,atol=2e-6,rtol=2e-6) for a,z in zip(reference,fast))
        first=int(b['times'][0]);changed=dict(b);changed['features']=b['features'].clone()
        changed['features'][first+1:]+=7.
        modified,_=predict(model,changed);assert torch.equal(logits[0],modified[0]),'Future observation changed earlier action'
        changed=dict(b);changed['labels']=(b['labels']+1)%b['mask'].sum(1)
        changed['values']=torch.ones_like(b['values']);changed['valueMask']=~b['valueMask']
        modified,modified_value=predict(model,changed)
        assert torch.equal(logits,modified) and torch.equal(value,modified_value),'Labels leaked into policy'
    replacement=copy.deepcopy(raw);key=next(k for k,v in replacement['decisions'].items() if v['targetEligible'])
    replacement['decisions'][key]['targetEligible']=False
    replacement['decisions'][key]['source']='emergency'
    kept=stream(replacement,'*');assert len(kept['labels'])==len(row['labels'])-1
    assert (kept['features']==row['features']).all(),'Excluded label changed remembered executed actions'
    loss=torch.nn.functional.cross_entropy(logits,b['labels'])+.25*value.square().mean();loss.backward()
    assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters())
    return dict(passed=True,sequenceParity=True,futureObservationInvariant=True,labelsNotInputs=True,
        emergencyHistoryRetained=True,censoredValueUnlabelled=True,finiteGradients=True,modelsTrained=0)


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.mkdir(exist_ok=False)
    with (ROOT/'results/.source-slot.lock').open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with compute_slot('private-teacher-fit-interface-contracts'):
            result=run();write(a.output/'contracts.json',result);print(json.dumps(result))


if __name__=='__main__':main()
