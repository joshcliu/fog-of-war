"""Measure independent searches on held-out private positions before integrating them."""
import json
from pathlib import Path
import statistics
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from benchmarks.compiled_reach.width_study import case_from
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.submission_composition.study import read, save, sha, unpack
from referee import FowBoard, fow_moves, observation


def main(plan):
    with compute_slot(plan['id']):
        out = ROOT / plan['output']
        out.mkdir(exist_ok=False)
        save(out / 'protocol.json', plan)
        def verify():
            for file, digest in plan['hashes'].items():
                assert sha(ROOT / file) == digest, file
        verify()
        unpack(ROOT / plan['archive'], out / 'bot', plan['archiveSha256'])
        hw = hardware(plan['resources'], len(plan['cases']))
        save(out / 'hardware.json', hw)

        def play(index, lane):
            spec = plan['cases'][index]
            case = case_from(plan, spec, out)
            folder = out / f'case-{index:02}'
            folder.mkdir()
            if case is None:
                return dict(ok=True,index=index,status='no eligible source')
            save(folder / 'private.json', case)
            actor = Path(__file__).with_name('second_look_synced.py')
            command = ['taskset','-c',','.join(map(str,hw['lanes'][lane])),str(ROOT / plan['python']),
                       '-I','-S','-B',str(actor),str(out / 'bot'),str(folder / 'private.json'),str(folder / 'decision.json')]
            with (folder / 'worker.log').open('x') as handle:
                subprocess.run(command,cwd=ROOT,stdout=handle,stderr=handle,check=True,timeout=310)
            row = read(folder / 'decision.json')
            if 'first' in row:
                for snapshot in [row['first'], *([row['second']] if 'second' in row else [])]:
                    for fen in set(snapshot['roots']):
                        board = FowBoard(fen)
                        assert board.turn == (case['side']=='white')
                        assert observation(board,board.turn) == case['observations'][-1]
                        assert set(m.uci() for m in fow_moves(board))==set(row['menu'])
                assert row['first']['move']==row['fallbackMove']
            return dict(ok=True,index=index,**{k:v for k,v in row.items() if k not in ('first','second','menu')},
                        first=row.get('first',{}).get('move'), second=row.get('second',{}).get('move'))

        cases = schedule(list(range(len(plan['cases']))),hw['lanes'],play,lambda r: save(out / f"finish-{r.get('index',r.get('spec'))}.json",r))
        attempts = [r for r in cases if r.get('status')=='second attempted']
        usable = [r for r in attempts if r['usable']]
        novel = [r['additionalBoards'] for r in usable]
        errors = [r for r in cases if not r['ok'] or r.get('elapsed',0)>r.get('total',0)]
        passed = (len(cases)==len(plan['cases']) and not errors and len(usable)>=8 and len(usable)==len(attempts)
                  and statistics.median(novel)>=16 and sum(r['first']!=r['second'] for r in usable)>=2)
        verify()
        save(out / 'gate.json', dict(passed=passed,cases=cases,finished=len(cases),attempted=len(attempts),
             usable=len(usable),medianNewBoards=statistics.median(novel) if novel else None,
             differentMoves=sum(r['first']!=r['second'] for r in usable),errors=len(errors)))


if __name__=='__main__':
    main(read(Path(sys.argv[-1])))
