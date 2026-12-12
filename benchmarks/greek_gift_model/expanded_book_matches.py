"""Fresh balanced-color playing screen for the separately frozen expanded book."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
import json
import os
from pathlib import Path
import random
import sys

from benchmarks.greek_gift_model import build_expanded_book as b
from benchmarks.greek_gift_model.expanded_book import ExpandedBook
from benchmarks.greek_gift_model import connected_book_study as pilot
from benchmarks.compute_slot import compute_slot

ID='local-v7-expanded-private-book-screen-2026-11-22-v1'
OUT=b.ROOT/'results'/ID
PLAN=b.HERE/'expanded_book_match_protocol.json'


def game(spec):
    side,seed=spec
    dest=OUT/f'{seed}-{side}'
    dest.mkdir()
    cmds=[]
    names=[]
    for color in b.SIDES:
        seat_seed=seed+int(color=='black')*1000000
        cmd=pilot.command('v7',seat_seed,dest/f'{color}.jsonl')
        if side==color:
            cmd[1]='FOGITOS_EXPANDED_BOOK=on'
            cmd[3]=str(b.OUT/'expanded-player.py')
        cmds.append(cmd)
        names.append('expanded' if side==color else 'v7')
    b.dump(dest/'commands.json',cmds)
    match=pilot.play.prior.referee.run_match(*cmds,base=180,increment=2,max_plies=800,white_name=names[0],black_name=names[1],match_id=dest.name)
    with gzip.open(dest/'replay.json.gz','xt') as f:json.dump(match,f)
    pilot.audit_frames(match,800)
    frames=match['frames']
    failed=match.get('failedSide')
    changes=[]
    source_counts=Counter()
    for color in b.SIDES:
        turns=pilot.play.prior.clocks(match,color)
        log=dest/f'{color}.jsonl'
        rows=[json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
        if not failed: assert len(turns)==len(rows) or (len(turns)==len(rows)+1 and len(rows)>=12)
        for turn,row in zip(turns,rows):
            assert turn['move']==row['move'] and abs(turn['bank']-row['bank'])<.0001
        if side!=color:continue
        mirror=ExpandedBook(b.OUT,side,seed+int(color=='black')*1000000+511)
        try:
            for (turn,key,_,action,views),row in zip(b.decisions(match,side),rows):
                picked,receipt=mirror.propose(views,row['bookNative'],row['decisionSource'])
                assert key==receipt['bookKey'] and action==picked and all(row[k]==v for k,v in receipt.items())
                source_counts[row['bookReason']]+=1
                if action!=row['bookNative']:
                    changes.append(dict(turn=turn,move=action,native=row['bookNative'],tier=row['bookTier']))
        finally:mirror.close()
    pts=.5 if match['result']=='1/2-1/2' else float(match['result']==('1-0' if side=='white' else '0-1'))
    row=dict(side=side,seed=seed,points=pts,failed=failed,reason=match['reason'],plies=len(frames)-1,changes=changes,sources=source_counts)
    b.dump(dest/'audit.json',row)
    return row


def run():
    p=b.read(PLAN)
    with compute_slot(ID):
        frozen=b.read(b.OUT/'provenance.json')
        assert pilot.hash_file(b.OUT/'provenance.json')==p['provenance']
        for name,digest in frozen['files'].items():
            assert pilot.hash_file(b.ROOT/name)==digest,name
        os.environ.update(FOW_TACTICAL32='tactical',FOW_STREAMED_SEARCH='0',FOW_PRIOR_MODEL=str(pilot.play.base.MODEL),
            FOW_PRIOR_PYTHON=sys.executable,FOW_PRIOR_SCRIPT=str(pilot.INFERENCE/'benchmarks/v6_tactical_sampler/server.py'),
            OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',PYTHONPATH=str(b.ROOT))
        OUT.mkdir(exist_ok=False)
        b.dump(OUT/'protocol.json',p)
        tasks=[(s,p['seed']+i) for i in range(12) for s in b.SIDES]
        random.Random(p['seed']).shuffle(tasks)
        b.dump(OUT/'roster.json',tasks)
        rows=[]
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures=[pool.submit(game,t) for t in tasks]
            for f in as_completed(futures):
                row=f.result()
                rows.append(row)
                with (OUT/'closed.jsonl').open('a') as out:print(json.dumps(row),file=out)
        pts=sum(r['points'] for r in rows)
        assert len(rows)==24
        b.dump(OUT/'result.json',dict(points=pts,games=len(rows),byColor={s:sum(r['points'] for r in rows if r['side']==s) for s in b.SIDES},
              forfeits=[r for r in rows if r['failed']],qualified=pts>=15 and not any(r['failed'] for r in rows),
              changes=sum(len(r['changes']) for r in rows), changedGames=sum(bool(r['changes']) for r in rows),
              wdl=dict(Counter(str(r['points']) for r in rows))))
        print((OUT/'result.json').read_text())


if __name__=='__main__':run()
