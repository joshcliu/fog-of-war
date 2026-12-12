"""Build and test per-board provenance and private paired continuations on Sketch5."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
from statistics import median
import subprocess
import sys
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.survival_value.witness_patch import changed


def main(path):
    p=read(path)
    out=ROOT/p['output']; work=ROOT/'.build'/p['id']
    with compute_slot(p['id']):
        out.mkdir();save(out/'protocol.json',p)
        try:
            for key,pin in {**p['hashes'],**p['remoteHashes']}.items():assert sha(ROOT/key)==pin,key
            hw=hardware(p['resources'],len(p['cases']));save(out/'hardware.json',hw)
            lanes=hw['lanes']
            py=ROOT/p['python']; tools=ROOT/p['rustBase']; work.mkdir()
            base=work/'base'
            with ZipFile(ROOT/p['archive']) as z:
                for name in z.namelist():
                    if name.startswith(('sources/misty/fow_rust/','correctness/native/')):
                        z.extract(name,base)
            crate=base/'sources/misty/fow_rust'
            orig=crate/'src/bounded.rs';orig.write_text(changed(orig.read_text()))
            env=dict(os.environ,PATH=str(tools/'cargo/bin')+os.pathsep+os.environ['PATH'],
                     CARGO_HOME=str(tools/'cargo'),RUSTUP_HOME=str(tools/'rustup'),PYO3_PYTHON=str(py),
                     CARGO_TARGET_DIR=str(work/'target'),CARGO_BUILD_JOBS='4',OPENBLAS_NUM_THREADS='1',
                     MKL_NUM_THREADS='1',OMP_NUM_THREADS='1',CUDA_VISIBLE_DEVICES='')
            with (out/'build.log').open('x') as log:
                subprocess.run(['taskset','-c',','.join(map(str,lanes[0])),str(py.parent/'maturin'),'build','--locked',
                                '--offline','--release','--interpreter',str(py),'--out',str(work/'wheels')],cwd=crate,
                                env=env,stdout=log,stderr=log,check=True,timeout=900)
            wheel,=list((work/'wheels').glob('*.whl'))
            with ZipFile(wheel) as z:z.extractall(work/'native')
            save(out/'build.json',dict(wheel=sha(wheel),module=sha(next((work/'native/fow_rust').glob('*.so'))),
                                       source=sha(orig),originalModule=sha(next((base/'correctness/native/fow_rust').glob('*.so')))))
            def unit(i,arm,cpus):
                dest=out/f'{i:02}-{arm}.json'
                native=work/'native' if arm=='tracked' else base/'correctness/native'
                cmd=['taskset','-c',','.join(map(str,cpus)),str(py),'-B',str(ROOT/p['probe']),
                     str(path.resolve()),str(i),arm,str(native),str(dest)]
                with dest.with_suffix('.log').open('x') as log:
                    proc=subprocess.run(cmd,env=env,stdout=log,stderr=log,timeout=350)
                return proc.returncode
            def lane(job):
                i,cpus=job
                codes={}
                for arm in (['base','tracked'] if i%2==0 else ['tracked','base']):
                    codes[arm]=unit(i,arm,cpus)
                return codes
            with ThreadPoolExecutor(len(lanes)) as pool:
                def batch(job):
                    lane_id,cpus=job
                    return [(i,lane((i,cpus))) for i in range(lane_id,len(p['cases']),len(lanes))]
                codes=dict(item for chunk in pool.map(batch,enumerate(lanes)) for item in chunk)
            save(out/'exits.json',codes)
            rows=[]
            for i,paths in enumerate(p['cases']):
                if any(codes[i].values()):continue
                orig,tracked=[read(out/f'{i:02}-{a}.json') for a in ('base','tracked')]
                valid=sum(r['pair'] is not None for r in tracked['paired'])
                rows.append(dict(case=i,worlds=tracked['worlds'],sampled=len(tracked['fens']),valid=valid,
                    timely=tracked['timelyPairs'],alternate=bool(tracked['selection']),rss=tracked['peakRssKiB'],
                    parity=orig['milestones']==tracked['milestones'] and orig['fens']==tracked['fens'],
                    updateRatio=tracked['seconds']/max(orig['seconds'],1e-9),
                    lower=tracked['missingMassLower'],linkStats=tracked['witnessStats']))
            gates=dict(parity=len(rows)==len(p['cases']) and all(r['parity'] for r in rows),
                       timely=sum(r['timely']>=24 for r in rows)>=7,distinctChoices=sum(r['alternate'] for r in rows)>=2,
                       cost=bool(rows) and median(r['updateRatio'] for r in rows)<=1.25,
                       memory=len(rows)==len(p['cases']) and all(r['rss']<2*1024**2 and r['linkStats'][1]<=p['maxLinks'] for r in rows))
            save(out/'review.json',dict(rows=rows,gates=gates,qualified=all(gates.values()),failures=sum(any(v.values()) for v in codes.values()),strengthGames=0))
        except BaseException as e:
            save(out/'failure.json',dict(error=repr(e)));raise

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--plan',type=Path,required=True)
    main(a.parse_args().plan)
