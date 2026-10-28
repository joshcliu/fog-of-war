"""Run private-history tree-reuse diagnostics under the parent's compute lock."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'results/sketch5-tree-reuse-2026-10-25'
PLAN=ROOT/'benchmarks/plans/sketch5-tree-reuse-2026-10-25.json'


def build_probe(directory,slot_fd):
    from sketch5_parallel import LINUX
    directory.mkdir(parents=True,exist_ok=False)
    binary=directory/'tree-reuse-probe'
    subprocess.run(['g++','-std=c++17','-O2','-pthread','-I',str(LINUX/'incumbent/native'),
        str(ROOT/'benchmarks/tree_reuse_probe.cpp'),'-o',str(binary)],check=True,cwd=ROOT,pass_fds=(slot_fd,))
    return binary


def preflight(directory,slot_fd):
    """Build and check a small private-history fixture before costly calibration."""
    from sketch5_parallel import run_logged,save,sha,LINUX
    from referee import FowBoard,observation,fow_moves
    binary=build_probe(directory,slot_fd)
    engine=LINUX/'incumbent/reference/assets/stockfish14'
    board=FowBoard();commands=['observe '+observation(board,True),'move e2e4']
    board.push_uci('e2e4');commands.append('observe '+observation(board,True))
    board.push_uci('e7e5');commands.extend(['observe '+observation(board,True),'solve'])
    rows=[]
    for reset in (0,1):
        folder=directory/str(reset)
        run=run_logged([binary,engine],folder,0,timeout=120,
            input_text='\n'.join([f'1 180 798000 {reset}',*commands])+'\n',slot_fd=slot_fd)
        if run['returncode']:raise RuntimeError('Tree preflight process failed')
        row=json.loads((folder/'stdout.txt').read_text())
        if row['move'] not in {m.uci() for m in fow_moves(board)}:raise ValueError('Illegal preflight move')
        if row['distinctRootBoards']<=0 or row['move'] not in row['uniformBeliefImmediateLoss']:
            raise ValueError('Missing diagnostic output')
        rows.append(row)
    if rows[0]['prefix']!=rows[1]['prefix']:raise ValueError('Preflight prefixes do not match')
    save(directory/'validation.json',{'passed':True,'prefixMatched':True,'binarySha256':sha(binary),
        'sourceSha256':sha(ROOT/'benchmarks/tree_reuse_probe.cpp'),'scope':'Engineering check; excluded from calibration and research samples'})


def run_study(workers,slot_fd):
    # This function is called by the calibrated parent; do not acquire the same
    # flock again in a child, which would deadlock. Inherit it across commands.
    from sketch5_parallel import hardware_gate,run_logged,save,sha,LINUX
    from referee import FowBoard
    plan=json.loads(PLAN.read_text());binary=build_probe(OUT,slot_fd)
    source=ROOT/'benchmarks/tree_reuse_probe.cpp'
    assets=ROOT/'results/time-management-2026-10-21/analysis'
    audits=json.loads((assets/'belief-audits.json').read_text())['cases']
    forensic=json.loads((assets/'forensics.json').read_text())['games']
    engine=LINUX/'incumbent/reference/assets/stockfish14'
    provenance={'workers':workers,'files':{str(p.relative_to(ROOT)):sha(p) for p in [PLAN,source,binary,engine,assets/'belief-audits.json',assets/'forensics.json']}}
    save(OUT/'provenance.json',provenance)
    tasks=[(key,seed) for key in plan['cases'] for seed in plan['seeds']]
    records=[]
    def pair(task,index,lane):
        key,seed=task;game_seed,color=key
        a=next(x for x in audits if (x['seed'],x['color'])==(game_seed,color))
        g=next(x for x in forensic if (x['seed'],x['color'])==(game_seed,color))
        exposure=next(x for x in g['exposures'] if x['color']==color)
        clock=exposure['metrics']['clockAtPrompt'];side=color=='white'
        commands=a['commands'][1:-1]+['solve']
        if not all(c=='solve' or c.startswith(('observe ','move ')) for c in commands):
            raise ValueError('Unexpected command may leak hidden state')
        rows={};arms=['retain','rebuild-at-target'] if index%2==0 else ['rebuild-at-target','retain']
        for arm in arms:
            folder=OUT/f'{game_seed}-{color}-{seed}'/arm
            header=f'{int(side)} {clock} {seed} {int(arm=="rebuild-at-target")}'
            run=run_logged([binary,engine],folder,lane,timeout=1200,input_text='\n'.join([header,*commands])+'\n',slot_fd=slot_fd)
            if run['returncode']:raise RuntimeError('Diagnostic failed: '+str(folder))
            m=json.loads((folder/'stdout.txt').read_text())
            board=FowBoard(exposure['boardBeforeFen']);move=m['move']
            from referee import fow_moves
            if move not in {x.uci() for x in fow_moves(board)}:raise ValueError('Invalid diagnostic move')
            board.push_uci(move);king=board.king(side)
            rows[arm]={'metrics':m,'immediateLossOnActualBoard':king is None or board.is_attacked_by(not side,king),**run}
        if rows['retain']['metrics']['prefix']!=rows['rebuild-at-target']['metrics']['prefix']:
            save(OUT/f'{game_seed}-{color}-{seed}'/'prefix-mismatch.json',rows)
            raise RuntimeError('Warm prefixes differ; comparison invalid')
        record={'gameSeed':game_seed,'color':color,'seed':seed,'lane':lane,'prefixMatched':True,'arms':rows}
        save(OUT/f'{game_seed}-{color}-{seed}'/'comparison.json',record)
        return record
    for offset in range(0,len(tasks),workers):
        hardware_gate()
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures=[pool.submit(pair,task,offset+lane,lane) for lane,task in enumerate(tasks[offset:offset+workers])]
            records.extend(f.result() for f in futures)
        save(OUT/'progress.json',{'status':'running','pairedComparisons':len(records),'plannedPairs':12,'workers':workers})
    if any(sha(ROOT/name)!=digest for name,digest in provenance['files'].items()):raise RuntimeError('Diagnostic provenance changed')
    summary=[]
    for record in records:
        row={k:record[k] for k in ('gameSeed','color','seed','prefixMatched')}
        row['arms']={arm:{'move':r['metrics']['move'],'distinctRootBoards':r['metrics']['distinctRootBoards'],
                         'rootWorlds':r['metrics']['rootWorlds'],'immediateLossOnActualBoard':r['immediateLossOnActualBoard'],
                         'uniformBeliefImmediateLoss':r['metrics']['uniformBeliefImmediateLoss'][r['metrics']['move']]}
                     for arm,r in record['arms'].items()}
        summary.append(row)
    save(OUT/'summary.json',{'status':'complete','pairedComparisons':12,'decisions':24,'workers':workers,
                           'strengthEvidence':False,'comparisons':summary})
    save(OUT/'progress.json',{'status':'complete','pairedComparisons':12,'plannedPairs':12,'workers':workers})
