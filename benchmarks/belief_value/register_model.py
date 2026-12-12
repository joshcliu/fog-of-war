"""Freeze a completed corpus and register the already specified model diagnostic.

Passive only: never launches a worker, modifies a bot or reads outcomes for
hyperparameter selection. Fails rather than registering from partial evidence.
"""
import argparse
from datetime import datetime,timezone
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.belief_value.data import freeze,read,save,sha


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--corpus-plan',type=Path,required=True)
    parser.add_argument('--review',type=Path,required=True);args=parser.parse_args()
    identity='sketch5-belief-value-model-2026-11-12-v1'
    planpath=ROOT/'benchmarks/plans'/(identity+'.json')
    inventory=ROOT/'results/belief-value-model-inputs-2026-11-12-v1.json'
    assert not planpath.exists() and not inventory.exists()
    inv=freeze(args.corpus_plan,args.review,inventory)
    assert inv['corpus']=='sketch5-belief-value-corpus-2026-11-12-v2'
    for split,minimum in zip(('train','validation','test'),(80,24,24)):
        assert inv['grouping']['groups'][split]>=minimum,(split,inv['grouping'])
    sources=[
        'benchmarks/compute_slot.py','benchmarks/continuation_value/study_v3.py',
        'benchmarks/belief_value/features.py','benchmarks/belief_value/model.py',
        'benchmarks/belief_value/data.py','benchmarks/belief_value/fit.py',
        'benchmarks/belief_value/model_review.py','benchmarks/belief_value/model_study.py',
        'benchmarks/belief_value/register_model.py','scripts/remote_learning.py',
        'scripts/learning/remote_worker.py','scripts/remote_worker.py','scripts/remote_compute.py',
        'docs/belief-value-model-protocol-2026-11-12-v1.md',
        str(inventory.relative_to(ROOT)),str(args.review.resolve().relative_to(ROOT)),
        str(args.corpus_plan.resolve().relative_to(ROOT))]
    env='results/sketch5-attacker-v2-2026-10-26/environment.txt'
    assert sha(ROOT/env)=='caa38ee57f806fdf793b1e72ce449b951786371757fc897cf8e920c7075cf24a'
    plan=dict(id=identity,status='registered',registeredAt=datetime.now(timezone.utc).isoformat(),
        runner='benchmarks/belief_value/model_study.py',output='results/'+identity,
        protocol='docs/belief-value-model-protocol-2026-11-12-v1.md',
        inventory=str(inventory.relative_to(ROOT)),python='.venv-attacker-v1/bin/python',
        environmentFile=env,resourceProfile='learning-rss-v1',
        resources=dict(maximumWorkers=2,maximumGpus=2,physicalCoresPerLane=2,
                       logicalCpusPerLane=4,workerRssGiB=24,aggregateRssGiB=64,gpuMemoryGiB=32),
        wallSeconds=14400,fitSeconds=1800,seeds=[92510001,92510002],bootstrapSeed=92520001,
        contractSeed=92530001,epochs=40,eligiblePlies=[4,200],
        hashes={n:sha(ROOT/n) for n in sources},remoteHashes={env:sha(ROOT/env)},
        strengthEvidence=False,automaticGames=False,defaultChanged=False)
    save(planpath,plan)
    print(planpath)


if __name__=='__main__':main()
