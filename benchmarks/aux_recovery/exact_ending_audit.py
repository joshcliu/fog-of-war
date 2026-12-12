"""Bounded private-history reconstruction; no strength games or parameter sweep."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard, observation
from compute_slot import compute_slot
from sketch5_parallel import hardware_gate, run_logged, save, sha
from run_depth_eval import verify_files


def main():
    plan_path=ROOT/'benchmarks/plans/sketch5-aux100-exact-audit-2026-10-28.json'
    plan=json.loads(plan_path.read_text());out=ROOT/plan['output'];out.mkdir(exist_ok=False)
    progress=dict(status='waiting',startedAt=datetime.now(timezone.utc).isoformat(),cases=[])
    save(out/'progress.json',progress)
    try:
        with compute_slot('Auxiliary recovery exact-ending diagnostic') as fd:
            save(out/'hardware.json',hardware_gate())
            verify_files(plan)
            lock=json.loads((ROOT/plan['priorLock']).read_text());verify_files(lock)
            save(out/'protocol.json',plan);deadline=time.monotonic()+plan['wallSeconds']
            for case in plan['cases']:
                frames=json.loads((ROOT/case['replay']).read_text())['frames']
                side=case['color']=='white';board=FowBoard()
                commands=[f'{int(side)} 1000000 4096 1 0']
                for before,after in zip(frames,frames[1:]):
                    if board.turn==side:
                        assert observation(board,side)==before[case['color']]
                        commands.append('observe '+before[case['color']])
                        if before['ply']==case['plyBefore']:
                            # Truth enters only the offline coverage/risk audit,
                            # after enumeration from private observations/actions.
                            commands.append('audit '+after['move']+' '+board.fen(en_passant='fen',promoted=True))
                            break
                        commands.append('move '+after['move'])
                    board.push(chess.Move.from_uci(after['move']))
                else:
                    raise ValueError('Target decision missing')
                budget=min(90,deadline-time.monotonic())
                if budget<=0:raise TimeoutError('Diagnostic wall budget exhausted')
                name=f'{case["seed"]}-{case["color"]}'
                result=run_logged([ROOT/plan['binary'],'--probe','belief-audit'],
                    out/name,0,timeout=budget,slot_fd=fd,input_text='\n'.join(commands)+'\n')
                if result['returncode']:raise ValueError(f'Probe failed: {name}')
                audit=json.loads((out/name/'stdout.txt').read_text())
                if audit['approximate'] or audit['reductions'] or audit['positions']!=case['expectedPositions'] or not audit['containsTrueState']:
                    raise ValueError(f'Exact reconstruction mismatch: {name}')
                entry=dict(**case,audit=audit,elapsedSeconds=result['elapsedSeconds'])
                progress['cases'].append(entry);progress['status']='diagnostic';save(out/'progress.json',progress)
                print(name,'positions',audit['positions'],'selected risk',audit['immediateLossFractions'][audit['selectedMove']],
                      'minimum risk',min(audit['immediateLossFractions'].values()),flush=True)
            verify_files(lock);verify_files(plan)
            progress.update(status='complete',completedAt=datetime.now(timezone.utc).isoformat(),strengthGames=0,
                qualification='Exact unweighted support fractions are not calibrated opponent probabilities or causal strength evidence.')
            save(out/'progress.json',progress);save(out/'summary.json',progress)
    except BaseException as error:
        progress.update(status='stopped; review required',error=repr(error));save(out/'progress.json',progress);raise


if __name__=='__main__':
    main()
