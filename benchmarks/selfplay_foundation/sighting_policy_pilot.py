"""Local, matched-budget PPO continuation with explicit private sighting inputs.

All final models precede held-out diagnostics. No search, arena submission,
clocked strength claims, partial-budget selection or automatic continuation.
"""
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
    with Path(path).open('x') as handle: json.dump(value, handle, indent=2); handle.write('\n')


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args(); plan = read(args.plan)
    if os.environ.get('FOW_SIGHTING_POLICY_HELD') != '1':
        raise SystemExit(subprocess.call([sys.executable, str(ROOT/'benchmarks/compute_slot.py'),
            '--label', plan['id'], '--', sys.executable, str(Path(__file__).resolve()), '--plan', str(args.plan)],
            cwd=ROOT, env=dict(os.environ, FOW_SIGHTING_POLICY_HELD='1')))
    with (ROOT/'results/.compute-slot.lock').open('a+') as lock:
        try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError: pass
        else: raise RuntimeError('Missing parent compute lock')
    assert plan['status'] == 'registered' and sys.platform == plan['resources']['platform']
    output = ROOT/plan['output']; output.mkdir(exist_ok=False); save(output/'protocol.json', plan)
    started = time.monotonic(); progress = dict(runs=[], evaluations=[])
    def verify():
        if time.monotonic()-started >= plan['wallSeconds']: raise TimeoutError('Overall pilot budget')
        if resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > plan['resources']['maxRssBytes']:
            raise MemoryError('Pilot RSS guard')
        for path, value in plan['hashes'].items():
            if sha(ROOT/path) != value: raise ValueError('Changed study input: '+path)
    def record(status):
        progress.update(status=status, checkedAt=datetime.now(timezone.utc).isoformat(), elapsedSeconds=time.monotonic()-started)
        tmp=output/'progress.tmp'; tmp.write_text(json.dumps(progress,indent=2)+'\n'); tmp.replace(output/'progress.json')
    try:
        verify(); record('runtime and policy contracts')
        freeze = subprocess.check_output([sys.executable, '-m', 'pip', 'freeze'], text=True)
        assert hashlib.sha256(freeze.encode()).hexdigest() == plan['runtime']['freezeSha256']
        (output/'environment.txt').write_text(freeze)
        with (output/'contracts.log').open('x') as log:
            result = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests',
                '-p', 'test_selfplay_sighting_policy.py', '-v'], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, timeout=120)
        save(output/'contracts.json', dict(returncode=result.returncode))
        if result.returncode: raise RuntimeError('Policy contracts failed')
        import numpy as np
        import torch
        from research.selfplay.bot import load
        from research.selfplay.sighting_policy import SightingPolicy, ARCHITECTURE, load_sighting
        from research.selfplay.episodes import state_digest, save_private_batch, BatchAborted
        from research.selfplay.league import allocate, collect_opponents
        from research.selfplay.learner import update, replay
        from research.selfplay.evaluation import evaluate_rules
        from benchmarks.selfplay_foundation.audit_league import audit_collection, audit_rules
        torch.set_num_threads(1)
        parent = load(ROOT/plan['parent']['path']).cpu().eval()
        assert state_digest(parent) == plan['parent']['stateDigest']
        training = plan['training']; finals = {}
        for spec in plan['runs']:
            verify(); torch.manual_seed(spec['modelSeed'])
            model = SightingPolicy.from_policy(parent, use_sightings=spec['useSightings']).cpu().eval()
            optimizer = torch.optim.Adam(model.parameters(), lr=training['learningRate'])
            optimizer_rng = np.random.default_rng(spec['optimizerSeed'])
            allocation_rng = np.random.default_rng(spec['allocationSeed'])
            folder = output/spec['id']; folder.mkdir()
            row = dict(id=spec['id'], useSightings=spec['useSightings'], games=0, decisions=0, updates=0,
                       initialStateDigest=state_digest(model), checkpoints=[], trainingMetricOnly=True)
            progress['runs'].append(row); run_start=time.monotonic(); next_seed=spec['gameSeedStart']
            while row['decisions'] < training['targetLearnerDecisions']:
                verify()
                if time.monotonic()-run_start > training['wallSecondsPerRun']-training['reserveSeconds']:
                    raise TimeoutError('Incomplete arm; no unequal-budget selection')
                index = row['updates']+1; batch=folder/f'batch-{index:05d}'; batch.mkdir()
                seeds=list(range(next_seed,next_seed+training['gamesPerBatch'])); next_seed+=len(seeds)
                assert seeds[-1] <= spec['gameSeedEnd']
                specs=allocate(seeds,training['pastPairs'],['parent'],allocation_rng)
                request=[dict(seed=s.seed,learnerWhite=s.learner_white,opponent=s.opponent) for s in specs]
                before=state_digest(model); save(batch/'request.json',dict(matches=request,behaviorDigest=before))
                record(spec['id']+f' collecting batch {index}')
                try:
                    episodes,report=collect_opponents(model,specs,{'parent':parent},'cpu',
                        training['maxEpisodePlies'],training['batchWallSeconds'])
                except BatchAborted as error:
                    save(batch/'failed-collection.json',error.audit); raise
                save(batch/'collection.json',report); save_private_batch(batch/'private-histories.npz',episodes)
                expected={k:before if k=='current' else plan['parent']['stateDigest'] for k in report['opponentDigests']}
                save(batch/'private-audit.json',audit_collection(report,request,before,expected))
                if index == 1:
                    with torch.no_grad():
                        original=replay(parent,episodes,'cpu'); enlarged=replay(model,episodes,'cpu')
                    for a,b in zip(original,enlarged):torch.testing.assert_close(a,b,atol=3e-6,rtol=3e-6)
                    save(folder/'initial-parity.json',dict(passed=True,episodes=len(episodes),
                        tolerance=3e-6,wholePrivatePrefixes=True,newChannelsZero=True))
                record(spec['id']+f' optimizing batch {index}'); begin=time.monotonic()
                learning=update(model,optimizer,episodes,before,optimizer_rng,'cpu',epochs=training['epochs'],
                    batch_players=training['batchPlayers'],lam=training['lambda'],clip=training['clip'],
                    entropy_weight=training['entropyWeight'],max_kl=training['maxKl'])
                learning['seconds']=time.monotonic()-begin; save(batch/'update.json',learning)
                assert learning['optimizerSteps']>0 and learning['afterDigest']!=before
                assert state_digest(parent)==plan['parent']['stateDigest']
                assert all(p.grad is None for p in parent.parameters())
                row['updates']+=1; row['games']+=len(seeds); row['decisions']+=report['learnerDecisions']
                row['elapsedSeconds']=time.monotonic()-run_start
                row['lastBatch']=dict(decisions=report['learnerDecisions'],collectionSeconds=report['elapsedSeconds'],
                    updateSeconds=learning['seconds'],behaviorAudit=learning['behaviorAudit'])
                del episodes; record(spec['id']+f' completed update {index}')
            path=folder/'final.pt'
            torch.save(dict(architecture=ARCHITECTURE,memorySize=model.memory_size,useSightings=spec['useSightings'],
                state=model.state_dict(),sourcePlanSha256=sha(args.plan),trainingDecisions=row['decisions'],
                trainingUpdates=row['updates'],warmStartSha256=plan['parent']['sha256'],runId=spec['id']),path)
            row['final']=dict(path=str(path.relative_to(ROOT)),sha256=sha(path),stateDigest=state_digest(model))
            row['cacheWeightNorm']=float(model.encoder[0].weight[:,23:].detach().norm())
            assert (row['cacheWeightNorm']>0) == spec['useSightings']
            row['targetReached']=True; save(folder/'summary.json',row); finals[spec['id']]=row['final']
            del model,optimizer
        verify(); save(output/'training-gate.json',dict(passed=True,runs=progress['runs']))
        evaluation=plan['evaluation']; folder=output/'evaluation'; folder.mkdir(); scores={}
        def loaded(name):
            if name=='parent':return parent
            entry=finals[name]; assert sha(ROOT/entry['path'])==entry['sha256']
            model=load_sighting(ROOT/entry['path']); assert state_digest(model)==entry['stateDigest']; return model
        for spec in evaluation['neural']:
            model=loaded(spec['candidate']); opponent=loaded(spec['opponent']); points=[]
            for block,offset in enumerate(range(0,len(spec['seeds']),64)):
                verify(); record('evaluating '+spec['id']+f' block {block}')
                batch=folder/(spec['id']+f'-block-{block}');batch.mkdir()
                seeds=spec['seeds'][offset:offset+64]
                matches=allocate(seeds,len(seeds)//2,['opponent'],np.random.default_rng(spec['allocationSeed']+block))
                request=[dict(seed=s.seed,learnerWhite=s.learner_white,opponent=s.opponent) for s in matches]
                save(batch/'request.json',request)
                try:episodes,report=collect_opponents(model,matches,{'opponent':opponent},'cpu',evaluation['maxEpisodePlies'],evaluation['batchWallSeconds'])
                except BatchAborted as error:save(batch/'failed-collection.json',error.audit);raise
                save(batch/'collection.json',report);save_private_batch(batch/'private-histories.npz',episodes)
                save(batch/'audit.json',audit_collection(report,request,state_digest(model),{'opponent':state_digest(opponent)}))
                points.extend(g['learnerPoints'] for g in report['games']);del episodes
            pairs=np.array([(points[i]+points[i+1])/2 for i in range(0,len(points),2)])
            rng=np.random.default_rng(spec['bootstrapSeed']);samples=pairs[rng.integers(len(pairs),size=(10000,len(pairs)))].mean(1)
            row=dict(id=spec['id'],points=sum(points),games=len(points),pointRate=float(pairs.mean()),pairedPoints=pairs.tolist(),
                     paired95Interval=np.quantile(samples,[.025,.975]).tolist(),diagnosticOnly=True)
            save(folder/(spec['id']+'-summary.json'),row);scores[spec['id']]=row;progress['evaluations'].append(row)
        rules={}
        for arm in ('control','sighting'):
            model=loaded(arm);rules[arm]={}
            for spec in evaluation['rules']:
                verify();name=arm+'-'+spec['style'];record('evaluating '+name)
                try:report=evaluate_rules(model,spec['seeds'],spec['style'],'cpu',evaluation['maxEpisodePlies'],evaluation['batchWallSeconds'])
                except BatchAborted as error:save(folder/(name+'-failed.json'),error.audit);raise
                save(folder/(name+'.json'),report);save(folder/(name+'-audit.json'),audit_rules(report))
                row=dict(id=name,points=report['points'],games=report['gameCount'],diagnosticOnly=True)
                rules[arm][spec['style']]=row;progress['evaluations'].append(row)
        total=sum(r['games'] for r in progress['evaluations']);assert total==evaluation['expectedGames']
        differences={style:(rules['sighting'][style]['points']-rules['control'][style]['points'])/rules['control'][style]['games'] for style in rules['control']}
        gate=evaluation['diagnosticGate']
        signal=(scores['sighting-v-control']['pointRate']>=gate['minHeadToHead']
            and scores['sighting-v-parent']['pointRate']>=gate['minParent']
            and all(x>=-gate['maxRuleRegression'] for x in differences.values()))
        verify();save(output/'gate.json',dict(passed=True,executionComplete=True,planSha256=sha(args.plan),
            diagnosticSignalPassed=signal,evaluationGames=total,comparisons=scores,rulePointRateDifference=differences,
            finalCheckpoints=finals,clockedStrengthEvidence=False,defaultChanged=False,selectedForSubmission=False,
            elapsedSeconds=time.monotonic()-started,peakRssBytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss))
        record('completed; independent audit and replication required')
    except BaseException as error:
        save(output/'failure.json',dict(error=repr(error),planSha256=sha(args.plan),noReroll=True));record('failed; retain partial evidence')
        raise


if __name__=='__main__':main()
