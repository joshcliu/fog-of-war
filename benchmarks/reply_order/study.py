"""Isolate each search in a frozen Linux actor; open outcomes only after runs."""
import argparse
from concurrent.futures import ProcessPoolExecutor,as_completed
import hashlib
import json
import multiprocessing
import os
from pathlib import Path
import random
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.belief_value.data import read, save, sha
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.study_v3 import hardware


def initialize(lanes):
    os.sched_setaffinity(0,lanes.get())


def private_input(game,case):
    ply=case['ply']
    side=case['side']
    actor=int(side=='black')
    assert ply%2==actor
    return dict(observations=[f[side] for f in game['frames'][:ply+1]],
                ownMoves={str(n):game['frames'][n+1]['move'] for n in range(actor,ply,2)},
                clock=game['frames'][ply]['clocks'][actor],side=side,ply=ply,seed=case['seed'])


def run_arm(plan_path,case,mode):
    plan=read(plan_path)
    folder=ROOT/plan['output']/case['id']
    result=folder/(mode+'.json')
    args=[str(ROOT/plan['nativePython']),'-I','-S','-B',str(ROOT/'benchmarks/reply_order/probe.py'),
          str(plan_path),str(folder/'private.json'),mode,str(result)]
    with (folder/(mode+'.log')).open('x') as log:
        proc=subprocess.run(args,stdout=log,stderr=subprocess.STDOUT,timeout=445,check=False)
    if proc.returncode!=0 or not result.is_file():
        return dict(game=case['id'],mode=mode,error='exit '+str(proc.returncode))
    return dict(game=case['id'],mode=mode,status=read(result)['status'],sha256=sha(result))


def main(plan_path):
    p=read(plan_path)
    out=ROOT/p['output']
    with compute_slot(p['id']):
        out.mkdir(exist_ok=False)
        save(out/'protocol.json',p)
        pins={**p['hashes'],**p['remoteHashes']}
        for name,item in read(ROOT/p['payload']/'package-manifest.json')['files'].items():
            pins[p['payload']+'/'+name]=item['sha256']
        def verify():
            for path, digest in pins.items():
                assert sha(ROOT/path)==digest,path
        verify()
        save(out/'pins.json',pins)
        hw=hardware(p)
        save(out/'hardware.json',hw)
        slots=out/'startup-slots'
        slots.mkdir()
        for n in range(2):
            (slots/str(n)).touch()
        jobs=[]
        for c in p['cases']:
            folder=out/c['id']
            folder.mkdir()
            save(folder/'private.json',private_input(read(ROOT/c['path']),c))
            jobs.extend((c,m) for m in ('native','uniform','learned'))
        random.Random(2111491111).shuffle(jobs)
        ctx=multiprocessing.get_context('spawn')
        lanes=ctx.Queue()
        for lane in hw['lanes']:
            lanes.put(lane)
        rows=[]
        try:
            with ProcessPoolExecutor(hw['workers'],mp_context=ctx,initializer=initialize,initargs=(lanes,)) as pool:
                pending={pool.submit(run_arm,plan_path,c,m):(c['id'],m) for c,m in jobs}
                for future in as_completed(pending):
                    gid,mode=pending[future]
                    try:
                        row=future.result()
                    except Exception as exc:
                        row=dict(game=gid,mode=mode,error=repr(exc))
                    rows.append(row)
                    tmp=out/'progress.tmp'
                    tmp.write_text(json.dumps(dict(done=len(rows),errors=sum('error' in r for r in rows))))
                    tmp.replace(out/'progress.json')
                    if 'error' in row:
                        for f in pending:
                            f.cancel()
                        break
        finally:
            save(out/'observed-jobs.json',rows)
        assert len(rows)==len(jobs) and all('error' not in r for r in rows), 'Check recorded job errors before continuing'
        verify()
        from benchmarks.reply_order.audit import analyze
        save(out/'comparison.json',analyze(out))


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--plan',required=True,type=Path)
    main(ap.parse_args().plan.resolve())
