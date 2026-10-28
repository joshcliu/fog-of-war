"""Fresh fixed-work calibration and scoped tree-reuse mechanism diagnostic.

Does not admit timed matches or replace the failed time-limited work gate.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import itertools
import json
import math
from pathlib import Path
import statistics
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'benchmarks'),str(ROOT/'vendor/mit-starter')]
from sketch5_parallel import hardware_gate,run_logged,save,sha,LINUX
from compute_slot import compute_slot
from calibrate_parallel import quantile
from run_depth_eval import verify_files
from referee import FowBoard,observation,fow_moves

PLAN=ROOT/'benchmarks/plans/sketch5-fixed-work-2026-10-25.json'
OUT=ROOT/'results/sketch5-fixed-work-2026-10-25'


def untimed(value):
    if isinstance(value,dict):
        return {k:untimed(v) for k,v in value.items() if 'seconds' not in k.lower()}
    if isinstance(value,list):return [untimed(v) for v in value]
    return value


def fixture(name):
    board=FowBoard();side=name=='white'
    commands=['observe '+observation(board,side)]
    if side:
        commands.append('move e2e4');board.push_uci('e2e4')
        commands.append('observe '+observation(board,side));board.push_uci('e7e5')
    else:board.push_uci('e2e4')
    commands.extend(['observe '+observation(board,side),'solve'])
    return side,commands,{m.uci() for m in fow_moves(board)}


def gate(blocks):
    result={};gm=lambda v:math.exp(statistics.mean(map(math.log,v)))
    for n in (2,4):
        mismatches=[];ratios=[];latencies={1:[],n:[]};speedups=[]
        for block in blocks:
            a,b=block['conditions']['1'],block['conditions'][str(n)]
            speedups.append(a['elapsedSeconds']/b['elapsedSeconds'])
            for lane,(x,y) in enumerate(zip(a['rows'],b['rows'])):
                if untimed(x['metrics'])!=untimed(y['metrics']):
                    mismatches.append({'block':block['id'],'lane':lane})
                tx,ty=x['metrics']['searchSeconds'],y['metrics']['searchSeconds']
                ratios.append(ty/tx);latencies[1].append(tx);latencies[n].append(ty)
        ratio=gm(ratios);tail=quantile(latencies[n],.95)/quantile(latencies[1],.95)
        speed=statistics.median(speedups)
        result[str(n)]={'passed':len(blocks)==12 and len(ratios)==48 and not mismatches
            and ratio<=1.1 and tail<=1.2 and speed>={2:1.5,4:2.5}[n],
            'exactOutputMismatches':mismatches,'geometricMeanSearchTimeRatio':ratio,
            'p95SearchTimeRatio':tail,'medianBatchThroughputSpeedup':speed,'pairedTasks':len(ratios)}
    return result


def main():
    OUT.mkdir(parents=True,exist_ok=False)
    progress={'status':'starting','startedAt':datetime.now(timezone.utc).isoformat(),
              'plannedBlocks':12,'plannedResearchPairs':12,'strengthEvidence':False}
    save(OUT/'progress.json',progress)
    try:
        with compute_slot('Sketch5 fixed-work parity calibration and tree diagnostic') as fd:
            save(OUT/'hardware.json',hardware_gate())
            frozen=json.loads((LINUX/'locked-plan.json').read_text());verify_files(frozen)
            subprocess.run([sys.executable,'-m','unittest','discover','-s','tests','-p',
                'test_sketch5_fixed_work.py','-v'],check=True,cwd=ROOT,pass_fds=(fd,))
            original=ROOT/'benchmarks/tree_reuse_probe.cpp'
            source=original.read_text()
            old='auto [chosen,m]=search->solve(belief,history,effective,0,true,end);'
            if source.count(old)!=1:raise ValueError('Probe source does not match reviewed target')
            generated=OUT/'fixed-work-probe.cpp'
            generated.write_text(source.replace(old,'auto [chosen,m]=search->solve(belief,history,1.,128,false);'))
            binary=OUT/'fixed-work-probe';engine=LINUX/'incumbent/reference/assets/stockfish14'
            subprocess.run(['g++','-std=c++17','-O2','-pthread','-I',str(LINUX/'incumbent/native'),
                str(generated),'-o',str(binary)],check=True,cwd=ROOT,pass_fds=(fd,))
            assets=ROOT/'results/time-management-2026-10-21/analysis'
            inputs=[Path(__file__),PLAN,original,generated,binary,engine,ROOT/'benchmarks/sketch5_parallel.py',
                    ROOT/'benchmarks/compute_slot.py',ROOT/'scripts/remote_worker.py',ROOT/'tests/test_sketch5_fixed_work.py',
                    assets/'belief-audits.json',assets/'forensics.json']
            hashes={str(p.relative_to(ROOT)):sha(p) for p in inputs}
            save(OUT/'provenance.json',{'files':hashes,'frozenPlanSha256':sha(LINUX/'locked-plan.json')})
            def run(directory,lane,side,clock,seed,reset,commands):
                header=f'{int(side)} {clock} {seed} {int(reset)}'
                execution=run_logged([binary,engine],directory,lane,timeout=1200,
                    input_text='\n'.join([header,*commands])+'\n',slot_fd=fd)
                if execution['returncode']:raise RuntimeError('Probe failed: '+str(directory))
                metrics=json.loads((directory/'stdout.txt').read_text())
                if metrics['iterations']!=138:raise ValueError('Fixed128-round target did not complete')
                return {'metrics':metrics,**execution}
            blocks=[];orders=list(itertools.permutations((1,2,4)))
            for repeat in range(6):
                for view in ('white','black'):
                    hardware_gate();side,commands,legal=fixture(view)
                    spec={'id':f'{repeat}-{view}','seed':49201+4*len(blocks),'conditions':{}}
                    for n in orders[repeat]:
                        start=time.monotonic();rows=[]
                        for offset in range(0,4,n):
                            with ThreadPoolExecutor(max_workers=n) as pool:
                                fs=[pool.submit(run,OUT/'calibration'/spec['id']/str(n)/str(lane),lane,
                                     side,180,spec['seed']+lane,False,commands) for lane in range(offset,offset+n)]
                                rows.extend(f.result() for f in fs)
                        if any(row['metrics']['move'] not in legal for row in rows):raise ValueError('Invalid calibration move')
                        spec['conditions'][str(n)]={'elapsedSeconds':time.monotonic()-start,'rows':rows}
                    blocks.append(spec)
                    with (OUT/'blocks.jsonl').open('a') as h:h.write(json.dumps(spec)+'\n')
                    progress.update(status='fixed-work calibration',completedBlocks=len(blocks));save(OUT/'progress.json',progress)
                    print('Fixed-work block',len(blocks),'/12',flush=True)
            result=gate(blocks);save(OUT/'calibration-summary.json',result)
            admitted=[n for n in (2,4) if result[str(n)]['passed']]
            if not admitted:
                progress.update(status='complete; fixed-work calibration failed; research not started');return
            workers=max(admitted)
            save(OUT/'selection.json',{'workers':workers,'scope':'fixed128-round diagnostic only','timedMatchesAdmitted':False})
            audits=json.loads((assets/'belief-audits.json').read_text())['cases']
            forensic=json.loads((assets/'forensics.json').read_text())['games']
            plan=json.loads(PLAN.read_text());experiment=plan['experiment']
            tasks=[(key,seed) for key in experiment['cases'] for seed in experiment['seeds']]
            records=[]
            def pair(task,index,lane):
                key,seed=task;game_seed,color=key;side=color=='white'
                a=next(x for x in audits if (x['seed'],x['color'])==(game_seed,color))
                g=next(x for x in forensic if (x['seed'],x['color'])==(game_seed,color))
                exposure=next(x for x in g['exposures'] if x['color']==color)
                commands=a['commands'][1:-1]+['solve']
                if not all(c=='solve' or c.startswith(('observe ','move ')) for c in commands):raise ValueError('Invalid private command')
                rows={};arms=['retain','rebuild-at-target']
                if index%2:arms.reverse()
                folder=OUT/'research'/f'{game_seed}-{color}-{seed}'
                for arm in arms:
                    row=run(folder/arm,lane,side,exposure['metrics']['clockAtPrompt'],seed,arm!='retain',commands)
                    board=FowBoard(exposure['boardBeforeFen']);move=row['metrics']['move']
                    if move not in {m.uci() for m in fow_moves(board)}:raise ValueError('Invalid diagnostic move')
                    board.push_uci(move);king=board.king(side)
                    row['immediateLossOnActualBoard']=king is None or board.is_attacked_by(not side,king)
                    rows[arm]=row
                matched=untimed(rows['retain']['metrics']['prefix'])==untimed(rows['rebuild-at-target']['metrics']['prefix'])
                record={'gameSeed':game_seed,'color':color,'seed':seed,'lane':lane,'prefixMatched':matched,'arms':rows}
                save(folder/'comparison.json',record)
                if not matched:raise ValueError('Prefix mismatch invalidates pair')
                return record
            for offset in range(0,len(tasks),workers):
                hardware_gate()
                progress.update(status='fixed-work tree diagnostic',workers=workers,completedPairs=len(records));save(OUT/'progress.json',progress)
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    fs=[pool.submit(pair,t,offset+lane,lane) for lane,t in enumerate(tasks[offset:offset+workers])]
                    records.extend(f.result() for f in fs)
                print('Tree pairs',len(records),'/12',flush=True)
            verify_files(frozen)
            if any(sha(ROOT/p)!=h for p,h in hashes.items()):raise ValueError('Study provenance changed')
            comparisons=[]
            for record in records:
                row={k:record[k] for k in ('gameSeed','color','seed','prefixMatched')}
                row['arms']={arm:{'move':r['metrics']['move'],'distinctRootBoards':r['metrics']['distinctRootBoards'],
                    'rootWorlds':r['metrics']['rootWorlds'],'expansions':r['metrics']['expansions'],
                    'searchSeconds':r['metrics']['searchSeconds'],'immediateLossOnActualBoard':r['immediateLossOnActualBoard'],
                    'uniformBeliefImmediateLoss':r['metrics']['uniformBeliefImmediateLoss'][r['metrics']['move']]}
                    for arm,r in record['arms'].items()}
                comparisons.append(row)
            save(OUT/'summary.json',{'status':'complete','workers':workers,'pairs':12,'decisions':24,
                'strengthEvidence':False,'timedMatchesAdmitted':False,'comparisons':comparisons})
            progress.update(status='complete; fixed-work tree diagnostic finished',completedPairs=12,workers=workers)
    except BaseException as error:
        progress.update(status='stopped; review required',error=repr(error));raise
    finally:
        progress['checkedAt']=datetime.now(timezone.utc).isoformat();save(OUT/'progress.json',progress)


if __name__=='__main__':main()
