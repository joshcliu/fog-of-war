"""One bounded Sketch5 attacker pilot, under remote_worker --gpu-pilot locks."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import math
import shutil
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from sketch5_parallel import hardware_gate, run_logged, save, sha, LANES
from run_depth_eval import verify_files, audit_pair

OUT = ROOT/'results/sketch5-attacker-v2-2026-10-26'
PLAN = ROOT/'benchmarks/plans/sketch5-attacker-v2-2026-10-26.json'
LINUX = ROOT/'results/sketch5-2026-10-25'


def main():
    if os.uname().nodename != 'sketch5.csail.mit.edu' or os.environ.get('FOW_GPU_PILOT') != '1':
        raise SystemExit('Only launch through Sketch5 GPU worker')
    if (OUT/'main-started.json').exists(): raise ValueError('Refusing duplicate or partial pilot rerun')
    save(OUT/'main-started.json', {'startedAt': datetime.now(timezone.utc).isoformat(), 'pid': os.getpid()})
    started = float(os.environ['FOW_PILOT_STARTED'])
    progress = {'startedAt': datetime.fromtimestamp(started, timezone.utc).isoformat(),
                'pid': os.getpid(), 'promotion': False, 'trainingGames': 0, 'trainingPoints': 0,
                'stages': {}, 'trainingStrengthEvidence': False, 'planSha256': sha(PLAN)}
    def checkpoint(**kwargs):
        progress.update(kwargs, checkedAt=datetime.now(timezone.utc).isoformat())
        save(OUT/'progress.json', progress)
        print(json.dumps(kwargs), flush=True)
    frozen = json.loads((LINUX/'locked-plan.json').read_text())
    sources = json.loads((OUT/'source-manifest.json').read_text())
    def verify():
        verify_files(frozen); verify_files(sources)
    try:
        verify(); save(OUT/'hardware.json', hardware_gate())
        checkpoint(status='private-input and training regression tests')
        test = run_logged([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests',
                           '-p', 'test_attacker.py', '-v'], OUT/'tests', 0, timeout=300)
        if test['returncode']: raise ValueError('Attacker regression tests failed')
        import numpy as np
        import torch
        from research.attacker.policy import batch
        from research.attacker.data import dataset, replay_rows
        from research.attacker.train import warmstart, update, advantages, save_model
        from research.attacker.rollout import native_command
        from referee import run_match
        if not torch.cuda.is_available(): raise ValueError('Registered CUDA device unavailable')
        torch.set_num_threads(2)
        torch.backends.cuda.matmul.allow_tf32 = False
        torch.backends.cudnn.allow_tf32 = False
        torch.set_float32_matmul_precision("highest")
        torch.cuda.set_per_process_memory_fraction(8*1024**3/torch.cuda.get_device_properties(0).total_memory, 0)
        save(OUT/'cuda.json', {'torch': torch.__version__, 'cuda': torch.version.cuda,
            'name': torch.cuda.get_device_name(0), 'visibleDevice': os.environ.get('CUDA_VISIBLE_DEVICES'),
            'allocatorLimitGiB': 8})
        checkpoint(status='verifying preserved imitation model and numerical repair')
        parent = ROOT/'results/sketch5-attacker-2026-10-26'
        audit_path = ROOT/'results/sketch5-attacker-parity-audit-2026-10-26/summary.json'
        audit = json.loads(audit_path.read_text())
        if audit['cpu-single']['maxError'] > 1e-6 or audit['cuda-strict']['maxError'] > 3e-4:
            raise ValueError('Recorded numerical repair diagnostic failed')
        if sha(parent/'warmstart.pt') != audit['modelSha256']:
            raise ValueError('Preserved imitation model hash changed')
        imitation = json.loads((parent/'imitation-summary.json').read_text())
        if not imitation['passesGate']: raise ValueError('Original offline gate did not pass')
        from research.attacker.policy import load_model
        for name in ('warmstart.pt','data-manifest.json','imitation-summary.json'):
            shutil.copy2(parent/name, OUT/name)
        model = load_model(OUT/'warmstart.pt').cuda()
        save(OUT/'numerical-repair.json', {'diagnosticSha256':sha(audit_path),
            'cpuLogprobError':audit['cpu-single']['maxError'],
            'cudaStrictLogprobError':audit['cuda-strict']['maxError'],
            'matmulTf32':False,'cudnnTf32':False,'originalTrainingGamesReused':0})
        verify(); checkpoint(status='preserved offline gate and numerical repair passed; starting RL', offlineGatePassed=True)
        optimizer = torch.optim.Adam(model.parameters(), lr=1e-4)
        rng = np.random.default_rng(798026)
        current = OUT/'warmstart.pt'; updates = []; completed_games = 0; points = 0.
        training_start = time.time()
        for step in range(32):
            # A whole update is one sixteen-game batch. Start no new batch late;
            # an incomplete/failed batch is retained and never used for learning.
            if time.time()-started > 3.5*3600-900: break
            verify(); checkpoint(status='collecting training games', update=step+1,
                activeModelSha256=sha(current), trainingGames=completed_games, trainingPoints=points)
            jobs = []
            for pair in range(8):
                seed = 71001+step*8+pair
                for color in ('white','black'):
                    jobs.append((seed, color, OUT/'rollouts'/f'{seed}-{color}'))
            executions = []
            with ThreadPoolExecutor(max_workers=4) as pool:
                for offset in range(0, len(jobs), 4):
                    futures = []
                    for lane, (seed,color,folder) in enumerate(jobs[offset:offset+4]):
                        command = ['env','CUDA_VISIBLE_DEVICES=',sys.executable,'-m','research.attacker.rollout',
                            '--model',str(current),'--seed',str(seed),'--color',color,'--output',str(folder/'game')]
                        futures.append(pool.submit(run_logged, command, folder, lane, timeout=900))
                    results = [f.result() for f in futures]; executions.extend(results)
                    if any(r['returncode'] for r in results):
                        raise ValueError('Training simulation failed; preserve whole batch; no reroll')
            rows = []; records = []
            for seed, color, folder in jobs:
                replay = json.loads((folder/'game/replay.json').read_text())
                old = json.loads((folder/'game/decisions.json').read_text())['decisions']
                if replay.get('failure') or replay['result'] == '*': raise ValueError('Invalid training trajectory')
                examples = replay_rows(replay, color == 'white')
                if len(examples) != len(old) or not examples: raise ValueError('Decision/trajectory mismatch')
                for example, metadata in zip(examples, old):
                    if example['selected'] != metadata['selected']: raise ValueError('Private action ordering changed')
                    example.update(metadata)
                reward = (0 if replay['result']=='1/2-1/2' else
                          1 if (replay['result']=='1-0') == (color=='white') else -1)
                advantages(examples, reward); rows.extend(examples)
                records.append({'seed':seed,'color':color,'points':(reward+1)/2,'plies':len(replay['frames'])-1,
                    'reason':replay['reason'],'replay':str((folder/'game/replay.json').relative_to(ROOT))})
            # Audit replay extraction and old policy probabilities before any update.
            model.eval()
            with torch.no_grad():
                sample = rows[::max(1,len(rows)//32)][:32]
                logits,_ = model(*batch(sample, 'cuda'))
                differences = [abs(float(logits.log_softmax(-1)[i,r['selected']])-r['logprob']) for i,r in enumerate(sample)]
                if max(differences) > 3e-4: raise ValueError('Private replay / frozen rollout-policy parity failed')
            update_report = update(model, optimizer, rows, rng)
            current = OUT/f'update-{step+1:02d}.pt'; save_model(current, model)
            completed_games += len(jobs); points += sum(r['points'] for r in records)
            update_report.update(update=step+1, games=records, modelSha256=sha(current),
                                 maxRolloutLogprobError=max(differences), trainingOnly=True)
            updates.append(update_report); save(OUT/'training-summary.json', {'updates':updates,
                'games':completed_games,'points':points,'strengthEvidence':False})
            checkpoint(status='training update complete', updates=len(updates), trainingGames=completed_games,
                trainingPoints=points, lastTrainingUpdate=update_report, model=str(current.relative_to(ROOT)))
        if len(updates) < 2:
            checkpoint(status='complete; fewer than two RL updates; pilot inconclusive; no screen'); return
        final = OUT/'final.pt'; save_model(final, model)
        model_hash = sha(final)
        selection = {'model':str(final.relative_to(ROOT)), 'sha256':model_hash, 'updates':len(updates),
            'trainingGames':completed_games,'rule':'Latest complete preregistered update; no win-rate checkpoint selection',
            'normalClockGamesUsedForTraining':0,'promotion':False}
        save(OUT/'selection.json', selection)
        # Free the GPU model before sequential normal-clock evaluations.
        del model, optimizer, rows; torch.cuda.empty_cache()
        os.sched_setaffinity(0, LANES[0])
        checkpoint(status='model frozen; sequential evaluations', finalModelSha256=model_hash)
        def evaluation(stage, model_path, seed, color, base, increment):
            verify()
            if sha(final) != model_hash: raise ValueError('Frozen learned policy changed')
            folder = OUT/'evaluation'/stage/f'{seed}-{color}'; folder.mkdir(parents=True, exist_ok=False)
            candidate_metrics = folder/'policy-metrics.jsonl'
            opponent_metrics = folder/f'{seed}-{color}-opponent-metrics.jsonl'
            candidate = ['env','CUDA_VISIBLE_DEVICES=',sys.executable,'-m','research.attacker.policy',
                '--model',str(model_path),'--seed',str(seed*2+(color=='white')),'--metrics',str(candidate_metrics)]
            opponent = native_command(seed, opponent_metrics, False)
            white, black = (candidate,opponent) if color=='white' else (opponent,candidate)
            replay = run_match(white,black,base,increment,match_id=f'{stage}-{seed}-{color}',
                white_name='learned' if color=='white' else 'incumbent',
                black_name='incumbent' if color=='white' else 'learned',max_plies=1000)
            name = f'{seed}-{color}.json'; save(folder/name,replay)
            score = (.5 if replay['result']=='1/2-1/2' else
                     float((replay['result']=='1-0') == (color=='white')) if replay['result']!='*' else 0)
            game = {'seed':seed,'color':color,'score':score,'result':replay['result'],
                'reason':replay['reason'],'failure':replay.get('failedSide'),'replay':name,
                'metrics':[json.loads(line) for line in candidate_metrics.read_text().splitlines()] if candidate_metrics.exists() else [],
                'modelSha256':sha(model_path),'strengthEvidence':stage=='screen'}
            save(folder/'summary.json',{'games':[game]})
            report = audit_pair(folder,increment,1); save(folder/'audit.json',report)
            stage_stats = progress['stages'].setdefault(stage, {'games':0,'points':0.,'wins':0,'draws':0,'losses':0,
                'candidateForfeits':0,'opponentForfeits':0,'clockAnomalies':[]})
            for key in ('games','points','wins','draws','losses','candidateForfeits','opponentForfeits'):
                stage_stats[key] += report[key]
            stage_stats['clockAnomalies'] += report['clockAnomalies']
            checkpoint(status=stage, activeGame=None)
            if report['candidateForfeits'] or report['opponentForfeits'] or report['clockAnomalies']:
                raise ValueError('Evaluation failure; count all failures, stop without reroll')
            verify()
        for stage,count,start,base,increment,model_path in [
                ('warmstart-control',8,72001,180,2,OUT/'warmstart.pt'),
                ('safety',8,72101,5,.05,final),('screen',24,72201,180,2,final)]:
            for seed in range(start,start+count//2):
                for color in ('white','black'):
                    if time.time()-started > 5.5*3600:
                        checkpoint(status='runtime cap; evaluation partial and inconclusive'); return
                    checkpoint(status=stage,activeGame=f'{seed}-{color}')
                    evaluation(stage,model_path,seed,color,base,increment)
            progress['stages'][stage]['complete'] = True; checkpoint()
        screen = progress['stages']['screen']; screen['passesGate'] = screen['points']>=15
        save(OUT/'screen-summary.json', screen)
        checkpoint(status=('complete; screen passed; fresh confirmation protocol required' if screen['passesGate'] else
                           'complete; screen failed advancement threshold'),promotion=False)
        verify()
    except BaseException as error:
        checkpoint(status='stopped; review required', error=repr(error)); raise


if __name__ == '__main__': main()
