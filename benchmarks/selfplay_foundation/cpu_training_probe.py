"""Bounded CPU-only recurrent PPO throughput probe; no playing checkpoint."""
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
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]


def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p): return json.loads(Path(p).read_text())
def save(p, value):
    temp = p.with_suffix('.tmp'); temp.write_text(json.dumps(value,indent=2)+'\n'); temp.replace(p)


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args(); plan = read(args.plan)
    assert plan['status'] == 'registered' and os.uname().nodename == 'sketch5.csail.mit.edu'
    assert os.environ.get('CUDA_VISIBLE_DEVICES') == '' and os.environ.get('FOW_GPU_PILOT') != '1'
    assert sorted(os.sched_getaffinity(0)) == plan['resources']['cpuAffinity']
    assert resource.getrlimit(resource.RLIMIT_AS)[0] == plan['resources']['addressSpaceGiB']*1024**3
    for name in ('.source-slot.lock','.compute-slot.lock'):
        with (ROOT/'results'/name).open('a+') as lock:
            try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError: pass
            else: raise RuntimeError('Parent lock missing')
    output = ROOT/plan['output']; output.mkdir(exist_ok=False); save(output/'protocol.json',plan)
    started = time.monotonic(); progress = dict(status='preflight',runs=[],strengthEvidence=False)
    def record(status):
        progress.update(status=status,checkedAt=datetime.now(timezone.utc).isoformat()); save(output/'progress.json',progress)
    def verify():
        for path,digest in plan['hashes'].items(): assert sha(ROOT/path)==digest,path
        if time.monotonic()-started >= plan['wallSeconds']: raise TimeoutError('Probe wall guard')
    try:
        verify()
        if os.getloadavg()[0]>plan['resources']['maxAdmissionLoad1']: raise RuntimeError('Host load admission')
        save(output/'admission.json',dict(load=os.getloadavg(),cpuPressure=Path('/proc/pressure/cpu').read_text()))
        freeze=subprocess.check_output([str(ROOT/'.tools/bin/uv'),'pip','freeze','--python',sys.executable],text=True)
        assert hashlib.sha256(freeze.encode()).hexdigest()==plan['runtime']['freezeSha256']
        (output/'environment.txt').write_text(freeze)
        contracts=[]
        for name in plan['contracts']:
            record('CPU contracts: '+name)
            with (output/(name+'.stdout')).open('x') as stdout,(output/(name+'.stderr')).open('x') as stderr:
                completed=subprocess.run([sys.executable,'-m','unittest','discover','-s','tests','-p',name,'-v'],
                    stdout=stdout,stderr=stderr,timeout=plan['contractTimeoutSeconds'],cwd=ROOT)
            contracts.append(dict(file=name,returncode=completed.returncode));save(output/'contracts.json',contracts)
            if completed.returncode: raise RuntimeError('CPU contract failure: '+name)
        import numpy as np
        import torch
        from research.selfplay.bot import load
        from research.selfplay.episodes import state_digest,save_private_batch,BatchAborted
        from research.selfplay.league import allocate,collect_opponents
        from research.selfplay.learner import update
        from benchmarks.selfplay_foundation.audit_league import audit_collection
        torch.set_num_threads(1);torch.set_float32_matmul_precision('highest')
        torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.benchmark=False
        assert not torch.cuda.is_available()
        config=plan['training']
        for spec in plan['runs']:
            verify();folder=output/spec['id'];folder.mkdir()
            torch.manual_seed(spec['modelSeed']);model=load(ROOT/plan['warmStart']['path']).cpu().eval()
            assert state_digest(model)==plan['warmStart']['stateDigest']
            optimizer=torch.optim.Adam(model.parameters(),lr=config['learningRate'])
            optimizer_rng=np.random.default_rng(spec['optimizerSeed']);allocation_rng=np.random.default_rng(spec['allocationSeed'])
            snapshots={entry['id']:load(ROOT/entry['path']).cpu().eval() for entry in plan['snapshots']}
            snapshot_digests={entry['id']:entry['stateDigest'] for entry in plan['snapshots']}
            assert all(state_digest(snapshots[k])==v for k,v in snapshot_digests.items())
            row=dict(id=spec['id'],games=0,decisions=0,updates=0,batches=[],playingCheckpoint=False)
            progress['runs'].append(row);run_start=time.monotonic()
            for index in range(config['batchesPerArm']):
                verify();begin=time.monotonic();batch=folder/f'batch-{index+1:05d}';batch.mkdir()
                first=spec['gameSeedStart']+index*config['gamesPerBatch'];seeds=list(range(first,first+config['gamesPerBatch']))
                specs=allocate(seeds,spec['pastPairs'],list(snapshots),allocation_rng)
                request=[dict(seed=s.seed,learnerWhite=s.learner_white,opponent=s.opponent) for s in specs]
                before=state_digest(model);save(batch/'request.json',dict(matches=request,behaviorDigest=before))
                record(spec['id']+f' collecting {index+1}')
                try: episodes,collection=collect_opponents(model,specs,snapshots,'cpu',config['maxEpisodePlies'],config['batchWallSeconds'])
                except BatchAborted as error: save(batch/'failed-collection.json',error.audit);raise
                save(batch/'collection.json',collection);save_private_batch(batch/'private-histories.npz',episodes)
                expected={key:before if key=='current' else snapshot_digests[key] for key in {s.opponent for s in specs}}
                save(batch/'private-audit.json',audit_collection(collection,request,before,expected))
                record(spec['id']+f' optimizing {index+1}');update_start=time.monotonic()
                learning=update(model,optimizer,episodes,before,optimizer_rng,'cpu',epochs=config['epochs'],
                    batch_players=config['batchPlayers'],lam=config['lambda'],clip=config['clip'],
                    entropy_weight=config['entropyWeight'],max_kl=config['maxKl'])
                learning['seconds']=time.monotonic()-update_start;save(batch/'update.json',learning)
                assert learning['optimizerSteps']>0 and learning['afterDigest']!=before
                assert all(state_digest(snapshots[k])==v for k,v in snapshot_digests.items())
                assert all(p.grad is None for s in snapshots.values() for p in s.parameters())
                row['updates']+=1;row['games']+=len(seeds);row['decisions']+=collection['learnerDecisions']
                row['batches'].append(dict(index=index+1,games=len(seeds),decisions=collection['learnerDecisions'],
                    collectionSeconds=collection['elapsedSeconds'],updateSeconds=learning['seconds'],
                    elapsedSeconds=time.monotonic()-begin,optimizerSteps=learning['optimizerSteps'],klStopped=learning['klStopped'],
                    load=os.getloadavg(),cpuPressure=Path('/proc/pressure/cpu').read_text()))
                del episodes;record(spec['id']+f' closed {index+1}')
            row['seconds']=time.monotonic()-run_start;row['decisionsPerSecond']=row['decisions']/row['seconds']
            row['peakParentRssBytes']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024
            row['frozenSnapshotsUnchanged']=True;row['finalDigest']=state_digest(model)
            save(folder/'summary.json',row);del model,optimizer,snapshots
        verify();games=sum(r['games'] for r in progress['runs']);assert games==plan['expectedGames']
        useful=all(r['decisionsPerSecond']>=plan['minimumDecisionsPerSecond'] for r in progress['runs'])
        save(output/'gate.json',dict(passed=True,cpuTrainingFeasible=useful,runs=progress['runs'],games=games,
            contracts=contracts,elapsedSeconds=time.monotonic()-started,newPlayingCheckpoint=False,strengthEvidence=False,
            interpretation='Short CPU feasibility estimate on fresh private episodes; not CPU/GPU numerical equivalence, sustained long-run scaling or playing strength. Larger training needs a fresh complete CPU protocol.'))
        record('completed CPU training feasibility probe; no playing checkpoint exported')
    except BaseException as error:
        progress['error']=repr(error);record('failed; preserve every completed/unfinished batch')
        save(output/'gate.json',dict(passed=False,error=repr(error),runs=progress['runs'],strengthEvidence=False));raise


if __name__=='__main__':main()
