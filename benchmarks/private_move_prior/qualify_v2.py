"""Self-locked Mac qualification of data and model contracts; never trains."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.private_move_prior.inventory import read,sha
from benchmarks.misty_reachability.local import locked_job,save


def identity(plan,out):
    freeze=subprocess.check_output([sys.executable,'-m','pip','freeze'],text=True)
    (out/'environment.txt').write_text(freeze)
    import hashlib
    if hashlib.sha256(freeze.encode()).hexdigest()!=plan['runtimeFreezeSha256']:
        raise ValueError('Qualified Python environment changed')
    import torch,numpy,chess
    torch.set_num_threads(1)
    result=dict(python=sys.version,executable=sys.executable,platform=platform.platform(),
                torch=torch.__version__,numpy=numpy.__version__,chess=chess.__version__,
                threads=torch.get_num_threads(),cudaUsed=False,modelUpdates=0)
    save(out/'runtime.json',result)
    return result


def phase(plan,name,out,root):
    if name=='build':
        binary=root/'native-policy'
        command=[plan['compiler'],'-O2','-std=c++17',str(ROOT/'benchmarks/private_move_prior/private_policy.cpp'),'-o',str(binary)]
        version=subprocess.check_output([plan['compiler'],'--version'],text=True)
        save(out/'command.json',dict(command=command,compiler=version))
        subprocess.run(command,check=True,timeout=110)
        subprocess.run([plan['compiler'],'-O2','-std=c++17',
            str(ROOT/'benchmarks/misty_observation_prior/policy.cpp'),
            '-o',str(root/'native-policy-fullstate-audit')],check=True,timeout=110)
        return dict(passed=True,binarySha256=sha(binary),sourceSha256=sha(ROOT/'benchmarks/private_move_prior/private_policy.cpp'))
    identity(plan,out)
    if name=='contracts':
        from benchmarks.private_move_prior.contracts_v2 import run
        return run(root/'native-policy',root/'native-policy-fullstate-audit')
    if name!='export':
        raise ValueError('Unknown qualification stage')
    from benchmarks.private_move_prior.prepare_v2 import export_game
    manifest=read(ROOT/plan['inventory'])
    for path,digest in manifest['sourceHashes'].items():
        if sha(ROOT/path)!=digest:
            raise ValueError('Frozen historical source changed: '+path)
    records=[]
    for i,spec in enumerate(manifest['games']):
        label=f'game-{i:04d}'
        row=export_game(spec,root/'native-policy',out/label)
        records.append(dict(id=spec['id'],group=spec['group'],split=spec['split'],family=spec['family'],
                            directory=label,recordSha256=sha(out/label/'record.json'),
                            decisions=sum(r['decisions'] for r in row['roles']),
                            captures=sum(r['captures'] for r in row['roles'])))
        save(out/'progress.json',dict(completedGames=len(records),expectedGames=len(manifest['games']),
                                      checkedAt=datetime.now(timezone.utc).isoformat()))
    save(out/'dataset.json',dict(inventorySha256=sha(ROOT/plan['inventory']),records=records,
                                modelFitted=False,strengthEvidence=False))
    totals=Counter()
    for r in records:totals[r['split']]+=r['decisions']
    if len(records)!=manifest['completeGames'] or sum(totals.values())!=manifest['decisions']:
        raise ValueError('Export omitted eligible decisions')
    for split in ['test-group','test-family']:
        subset=[r for r in records if r['split']==split]
        captures=sum(r['captures'] for r in subset)
        if not 0<captures<sum(r['decisions'] for r in subset):
            raise ValueError('A test split lacks capture or quiet decisions')
    return dict(passed=True,completeGames=len(records),decisions=sum(totals.values()),
                splitDecisions=dict(totals),datasetSha256=sha(out/'dataset.json'),
                nativeBaselineOnly=True,learnedPredictionsOnHistoricalTest=0,
                modelUpdates=0,strengthEvidence=False)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--phase',choices=['build','contracts','export']);p.add_argument('--output',type=Path)
    args=p.parse_args();plan=read(args.plan)
    if plan['status']!='registered' or plan['purpose']!='offline-qualification':
        raise ValueError('This runner accepts only a registered qualification')
    root=ROOT/plan['output']
    if args.phase:
        try:
            save(args.output/'result.json',phase(plan,args.phase,args.output,root))
        except BaseException as exc:
            save(args.output/'failure.json',dict(passed=False,error=repr(exc),modelFitted=False))
            raise
        return
    if sys.platform!='darwin':
        raise ValueError('This preflight is Mac-only; Linux needs its own qualification')
    with locked_job(args.plan) as job:
        started=time.monotonic()
        job.env.update(PYTHONPATH=os.pathsep.join([str(ROOT),str(ROOT/'vendor/mit-starter')]),
                       OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',CUDA_VISIBLE_DEVICES='')
        for name in plan['hashes']:
            if name.startswith(('research/','native/','vendor/')):
                dest=root/'source-snapshot'/name;dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(ROOT/name,dest)
        for name,seconds in [('build',120),('contracts',120),('export',900)]:
            if time.monotonic()-started>plan['activeWallSeconds']:
                raise TimeoutError('Qualification active wall budget')
            folder=job.run(name,[sys.executable,__file__,'--plan',args.plan.resolve(),
                                '--phase',name,'--output',root/name],seconds)
            if not read(folder/'result.json')['passed']:
                raise ValueError('Qualification stage failed')
        folder=job.run('review',[sys.executable,ROOT/'benchmarks/private_move_prior/review.py',
                       '--plan',args.plan.resolve(),'--output',root/'review/result.json'],120)
        independent=read(folder/'result.json')
        if not independent['passed']:
            raise ValueError('Independent export review failed')
        result=read(root/'export/result.json')
        save(root/'gate.json',dict(result,contracts=read(root/'contracts/result.json'),independentReview=independent,
             protocolSha256=sha(args.plan),activeSeconds=time.monotonic()-started,
             linuxQualified=False,modelFitted=False,defaultChanged=False,
             next='Independent data/split review, then a separately registered two-seed Linux fitting protocol. No automatic training or games.'))
        job.record(qualified=True,modelFitted=False,defaultChanged=False)


if __name__=='__main__':main()
