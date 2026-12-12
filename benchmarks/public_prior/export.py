"""Frozen-weight conversion and independent Torch/NumPy CPU parity."""
import argparse
import json
from pathlib import Path
import sys
import time
import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from benchmarks.public_policy.learning_data import arrays, read, save, sha
from benchmarks.public_policy.learning_model import Policy
from benchmarks.public_prior.features import prefix
from benchmarks.public_prior.inference import Prior


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True)
    a=ap.parse_args();plan=read(a.plan);out=ROOT/plan['output']
    torch.set_num_threads(1); torch.set_num_interop_threads(1)
    rows=[]
    for case in plan['cases']:
        private=prefix(read(ROOT/case['replay']),case['side'],case['ply'])
        save(out/(case['id']+'-private.json'), private);rows.append(dict(features=private['features']))
    reports=[]
    for selected in plan['models']:
        checkpoint=ROOT/selected['path'];assert sha(checkpoint)==selected['sha256']
        saved=torch.load(checkpoint,map_location='cpu',weights_only=True)
        assert saved['arm']=='current' and saved['seed']==selected['seed']
        model=Policy('current');model.load_state_dict(saved['state']);model.eval()
        converted=out/f"current-{selected['seed']}.json"
        save(converted,dict(schema=1,arm='current',checkpointSha256=sha(checkpoint),
            weights={k:v.tolist() for k,v in saved['state'].items()}))
        pure=Prior(converted);errors=[];permutation=[]
        with torch.inference_mode():
            expected=model(*arrays(rows)).numpy()
        for i,row in enumerate(rows):
            feature=row['features'];observed=pure(feature);legal=feature['legal']
            errors.append(float(np.max(np.abs(expected[i,:len(legal)]-[observed[m] for m in legal]))))
            reverse=dict(feature,legal=list(reversed(legal)));p=pure(reverse)
            permutation.append(max(abs(observed[m]-p[m]) for m in legal))
            changed=dict(feature,memory='?'*64,ages=[128]*64,previousView='?'*64)
            assert pure(changed)==observed, 'Current depends on unused history planes'
            assert all(p>0 for p in observed.values()) and abs(sum(observed.values())-1)<1e-6
        assert max(errors)<=1e-5 and max(permutation)<=1e-6
        for _ in range(20):pure(rows[0]['features'])
        latencies=[]
        for i in range(320):
            begin=time.perf_counter();pure(rows[i%len(rows)]['features']);latencies.append(time.perf_counter()-begin)
        p95=float(np.quantile(latencies,.95));assert p95<=.020, 'Root proposal CPU latency over20ms'
        reports.append(dict(seed=selected['seed'],checkpointSha256=sha(checkpoint),convertedSha256=sha(converted),
            maxProbabilityError=max(errors),maxPermutationError=max(permutation),
            cpuSeconds=latencies,p95Seconds=p95,passed=True))
    save(out/'conversion.json',dict(passed=True,reports=reports,privateCases=len(rows),trained=False))


if __name__=='__main__':main()
