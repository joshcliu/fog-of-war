"""CPU diagnostic of a completed training checkpoint; no incomplete-arm selection."""
import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path): return json.loads(Path(path).read_text())
def save(path, value):
    temp = path.with_suffix('.tmp'); temp.write_text(json.dumps(value, indent=2)+'\n'); temp.replace(path)


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args(); plan = read(args.plan)
    assert plan['status'] == 'registered' and os.uname().nodename == 'sketch5.csail.mit.edu'
    assert os.environ.get('FOW_GPU_PILOT') != '1'; os.environ['CUDA_VISIBLE_DEVICES'] = ''
    assert sorted(os.sched_getaffinity(0)) == plan['resources']['cpuAffinity']
    assert resource.getrlimit(resource.RLIMIT_AS)[0] == plan['resources']['parentAddressSpaceGiB']*1024**3
    if os.getloadavg()[0] > plan['resources']['maxAdmissionLoad1']: raise RuntimeError('Host pressure admission')
    for name in ('.source-slot.lock', '.compute-slot.lock'):
        with (ROOT / 'results' / name).open('a+') as lock:
            try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError: pass
            else: raise RuntimeError('Missing parent lock')
    output = ROOT / plan['output']; output.mkdir(exist_ok=False); save(output/'protocol.json', plan)
    start = time.monotonic(); progress = dict(status='initializing', evaluations=[], strengthEvidence=False)

    def record(status):
        progress.update(status=status, checkedAt=datetime.now(timezone.utc).isoformat()); save(output/'progress.json', progress)

    def verify():
        assert time.monotonic()-start < plan['wallSeconds']
        for name, digest in plan['hashes'].items(): assert sha(ROOT/name) == digest, name

    try:
        verify(); record('frozen runtime and completed-checkpoint provenance')
        freeze = subprocess.check_output([str(ROOT/'.tools/bin/uv'),'pip','freeze','--python',sys.executable],text=True)
        assert hashlib.sha256(freeze.encode()).hexdigest() == plan['runtime']['freezeSha256']
        (output/'environment.txt').write_text(freeze)
        review = read(ROOT/plan['trainingReview']); assert review['passed'] and not review['studySucceeded']
        completed = next(r for r in review['runs'] if r['id']=='seed1-current')
        assert completed['targetReached'] and completed['final']['sha256'] == plan['models'][1]['sha256']
        import numpy as np
        import torch
        from research.selfplay.bot import load
        from research.selfplay.episodes import state_digest, BatchAborted
        from research.selfplay.evaluation import evaluate_rules
        from research.selfplay.league import allocate, collect_opponents
        from benchmarks.selfplay_foundation.audit_league import audit_collection, audit_rules
        torch.set_num_threads(1); torch.set_float32_matmul_precision('highest')
        torch.backends.cudnn.benchmark = False; torch.backends.cuda.matmul.allow_tf32 = False
        models = {m['id']: load(ROOT/m['path']).cpu().eval() for m in plan['models']}
        entries = {m['id']:m for m in plan['models']}
        assert all(state_digest(models[k]) == entries[k]['stateDigest'] for k in models)
        results = {}
        for entry in plan['models']:
            key = entry['id']; results[key] = {}
            for rule in plan['rules']:
                verify(); name = key+'-'+rule['style']; record(name)
                try:
                    result = evaluate_rules(models[key],rule['seeds'],rule['style'],'cpu',
                        plan['maxEpisodePlies'],plan['batchWallSeconds'])
                except BatchAborted as error:
                    save(output/(name+'-failed.json'),error.audit); raise
                assert [(g['seed'],g['candidateWhite']) for g in result['games']] == [(s,side) for s in rule['seeds'] for side in (True,False)]
                save(output/(name+'.json'),result); save(output/(name+'-audit.json'),audit_rules(result))
                compact = dict(id=name,**{k:result[k] for k in ('points','gameCount','pairedPoints')})
                results[key][rule['style']] = compact; progress['evaluations'].append(compact)
        spec = plan['headToHead']; points=[]
        for block, offset in enumerate(range(0,len(spec['seeds']),64)):
            verify(); record('continued-versus-warm-start block '+str(block))
            seeds=spec['seeds'][offset:offset+64]
            matches=allocate(seeds,len(seeds)//2,['warm'],np.random.default_rng(spec['allocationSeed']+block))
            request=[dict(seed=s.seed,learnerWhite=s.learner_white,opponent=s.opponent) for s in matches]
            folder=output/f'head-to-head-{block}'; folder.mkdir(); save(folder/'request.json',request)
            try:
                episodes,result=collect_opponents(models['continued'],matches,{'warm':models['warm']},'cpu',
                    plan['maxEpisodePlies'],plan['batchWallSeconds'])
            except BatchAborted as error:
                save(folder/'failed-collection.json',error.audit); raise
            save(folder/'collection.json',result)
            save(folder/'audit.json',audit_collection(result,request,entries['continued']['stateDigest'],{'warm':entries['warm']['stateDigest']}))
            points.extend(g['learnerPoints'] for g in result['games']); del episodes
        paired=[(points[i]+points[i+1])/2 for i in range(0,len(points),2)]
        rng=np.random.default_rng(spec['bootstrapSeed']); a=np.asarray(paired)
        interval=np.quantile(a[rng.integers(len(a),size=(10000,len(a)))].mean(axis=1),[.025,.975]).tolist()
        head=dict(id='continued-versus-warm',points=sum(points),gameCount=len(points),pairedPoints=paired,
            pointRate=float(np.mean(paired)),paired95PercentileInterval=interval)
        save(output/'head-to-head-summary.json',head); progress['evaluations'].append(head)
        assert sum(r['gameCount'] for r in progress['evaluations']) == plan['expectedGames']
        assert all(state_digest(models[k]) == entries[k]['stateDigest'] for k in models); verify()
        save(output/'gate.json',dict(passed=True,integrityOnly=True,games=plan['expectedGames'],rules=results,
            headToHead=head,modelWeightsChanged=False,strengthEvidence=False,selectedModel=False,
            elapsedSeconds=time.monotonic()-start,
            limitation='One completed training seed, unclocked CPU diagnostic. Does not evaluate the failed historical arm or establish arena/historical-population strength.'))
        record('completed diagnostic; no model selected')
    except BaseException as error:
        progress['error']=repr(error); record('failed; preserve every attempted game')
        save(output/'gate.json',dict(passed=False,error=repr(error),strengthEvidence=False)); raise


if __name__=='__main__': main()
