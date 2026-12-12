"""Two fixed CPU fits in parallel, then sealed development-only scoring."""
import argparse
from datetime import datetime,timezone
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.root_weighting.marginal_fit_v2 import read,save,sha,load,evaluate,metrics,gates,setup
from research.selfplay.root_marginal_v2 import RootMarginalScorer


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args();plan=read(a.plan)
    out=ROOT/plan['output'];out.mkdir(exist_ok=False);start=time.monotonic();children=[];logs=[]
    def progress(stage,**kwargs):
        temp=out/'progress.new';temp.write_text(__import__('json').dumps(dict(stage=stage,checkedAt=datetime.now(timezone.utc).isoformat(),**kwargs),indent=2)+'\n');temp.replace(out/'progress.json')
    try:
        with compute_slot(plan['id']):
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            assert read(ROOT/plan['qualification'])['passed']
            save(out/'protocol.json',plan);save(out/'inputs-before.json',plan['hashes'])
            setup()
            from benchmarks.root_weighting.marginal_contracts_v2 import mechanics
            preflight=out/'linux-preflight';preflight.mkdir()
            save(preflight/'review.json',mechanics(dict(dataset=plan['dataset'],seed=plan['qualificationSeed']),preflight))
            all_cpus=[c for s in plan['fits'] for c in s['cpus']]
            assert len(all_cpus)==len(set(all_cpus)) and set(all_cpus)<=os.sched_getaffinity(0)
            save(out/'hardware.json',dict(cpus=all_cpus,loadAverage=os.getloadavg(),torch=torch.__version__,gpuUsed=False))
            for spec in plan['fits']:
                log=(out/(str(spec['seed'])+'.log')).open('xb');logs.append(log)
                child=subprocess.Popen([sys.executable,'-B','benchmarks/root_weighting/marginal_fit_v2.py','--plan',str(a.plan),'--seed',str(spec['seed'])],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
                children.append((spec,child))
            progress('training',workers=[dict(seed=s['seed'],pid=c.pid,cpus=s['cpus']) for s,c in children])
            while any(c.poll() is None for _,c in children):
                if any(c.returncode not in (None,0) for _,c in children):raise RuntimeError('Fixed fit failed; preserve both attempts')
                if time.monotonic()-start>plan['wallSeconds']-60:raise TimeoutError('Study wall budget')
                time.sleep(1)
            assert all(c.returncode==0 for _,c in children)
            checkpoints={str(s['seed']):sha(out/str(s['seed'])/'final.pt') for s,c in children}
            save(out/'fits-sealed.json',checkpoints);progress('evaluation')
            results={}
            for spec in plan['fits']:
                folder=out/str(spec['seed']);payload=torch.load(folder/'final.pt',map_location='cpu',weights_only=True)
                assert payload['encoder']==spec['encoder'] and payload['epochs']==plan['fit']['epochs']
                model=RootMarginalScorer();model.load_state_dict(payload['state'])
                games=load(plan['dataset'],'fit',spec['encoder'])+load(plan['dataset'],'development',spec['encoder'])
                output=folder/'evaluation';output.mkdir();predictions=evaluate(model,games,spec['encoder'],output)
                save(output/'predictions.json',predictions)
                values=metrics(plan['dataset'],predictions,spec['encoder'],plan['bootstrapSeed']);gate=gates(values)
                save(output/'metrics.json',values);save(output/'gate.json',gate);results[str(spec['seed'])]=gate
                assert sha(folder/'final.pt')==checkpoints[str(spec['seed'])]
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            save(out/'inputs-after.json',plan['hashes'])
            save(out/'gate.json',dict(passed=all(x['passed'] for x in results.values()),fits=results,developmentOnly=True,
                 strengthEvidence=False,automaticGames=False,defaultChanged=False,arenaUpload=False))
            progress('completed');save(out/'terminal.json',dict(failed=False,seconds=time.monotonic()-start,completedAt=datetime.now(timezone.utc).isoformat()))
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error)));progress('failed');raise
    finally:
        for _,c in children:
            if c.poll() is None:c.terminate()
        for _,c in children:
            try:c.wait(timeout=5)
            except subprocess.TimeoutExpired:c.kill();c.wait()
        for log in logs:log.close()


if __name__=='__main__':main()
