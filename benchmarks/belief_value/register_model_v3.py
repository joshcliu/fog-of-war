"""Register unchanged model arms only after the fresh held-out cohort passes."""
import argparse
from datetime import datetime,timezone
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.belief_value.data import read,save,sha
from benchmarks.belief_value.freeze_reuse_v3 import freeze


def main():
    p=argparse.ArgumentParser();p.add_argument('--holdout-plan',type=Path,required=True)
    p.add_argument('--review',type=Path,required=True);a=p.parse_args()
    identity='sketch5-belief-value-model-2026-11-12-v3'
    target=ROOT/'benchmarks/plans'/(identity+'.json');inventory=ROOT/'results/belief-value-model-inputs-2026-11-12-v3.json'
    assert not target.exists() and not inventory.exists()
    freeze(a.holdout_plan,a.review,inventory)
    sources=['benchmarks/compute_slot.py','benchmarks/continuation_value/study_v3.py',
        *['benchmarks/belief_value/'+n+'.py'for n in ('features','model','data','fit','model_review','model_study','freeze_reuse_v3','register_model_v3')],
        'scripts/remote_learning.py','scripts/learning/remote_worker.py','scripts/learning/process_tree.py',
        'scripts/remote_worker.py','scripts/remote_compute.py',
        'docs/belief-value-model-protocol-2026-11-12-v1.md','docs/belief-value-model-protocol-2026-11-12-v2.md',
        'docs/belief-value-model-protocol-2026-11-12-v3.md',
        str(inventory.relative_to(ROOT)),str(a.review.resolve().relative_to(ROOT)),str(a.holdout_plan.resolve().relative_to(ROOT))]
    env='results/sketch5-attacker-v2-2026-10-26/environment.txt'
    assert sha(ROOT/env)=='caa38ee57f806fdf793b1e72ce449b951786371757fc897cf8e920c7075cf24a'
    plan=dict(id=identity,status='registered',registeredAt=datetime.now(timezone.utc).isoformat(),
        runner='benchmarks/belief_value/model_study.py',output='results/'+identity,
        protocol='docs/belief-value-model-protocol-2026-11-12-v3.md',inventory=str(inventory.relative_to(ROOT)),
        python='.venv-attacker-v1/bin/python',environmentFile=env,resourceProfile='learning-rss-v1',
        resources=dict(maximumWorkers=2,maximumGpus=2,physicalCoresPerLane=2,logicalCpusPerLane=4,
                       workerRssGiB=24,aggregateRssGiB=64,gpuMemoryGiB=32),
        wallSeconds=14400,fitSeconds=1800,seeds=[94210001,94210002],bootstrapSeed=94220001,
        contractSeed=94230001,epochs=40,eligiblePlies=[4,200],
        hashes={n:sha(ROOT/n)for n in sources},remoteHashes={env:sha(ROOT/env)},
        strengthEvidence=False,automaticGames=False,defaultChanged=False)
    save(target,plan);print(target)


if __name__=='__main__':main()
