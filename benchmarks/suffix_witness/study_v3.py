"""Registered native feasibility study; isolated source and no strength games."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.sketch5_parallel import save
from benchmarks.suffix_witness import build
import benchmarks.guard_monotonic_games.run as execute

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):return json.loads(Path(path).read_text())

def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args();plan=read(a.plan)
    assert sys.platform=='linux' and plan['status']=='registered'
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(exist_ok=False);save(out/'protocol.json',plan)
        started=time.monotonic();failed=True;generated={};pins={**plan['hashes'],**plan['remoteHashes']}
        def verify():
            for name,digest in {**pins,**generated}.items():assert sha(ROOT/name)==digest,name
            return {**pins,**generated}
        def progress(status):save(out/'progress.json',dict(status=status,checkedAt=datetime.now(timezone.utc).isoformat()))
        try:
            save(out/'inputs-before.json',verify());hw=hardware(plan['resources'],3);save(out/'hardware.json',hw)
            execute.LANES=hw['lanes'];assert len(execute.LANES)==3
            os.sched_setaffinity(0,{cpu for lane in execute.LANES for cpu in lane})
            progress('building isolated native witness API');save(out/'patch.json',build.prepare(plan))
            target=ROOT/plan['build'];python=ROOT/plan['python'];toolchain=ROOT/'.build/misty-5ba2c31-v1'
            for path in (target/'source').rglob('*'):
                if path.is_file():generated[str(path.relative_to(ROOT))]=sha(path)
            env=['env','CARGO_HOME='+str(toolchain/'cargo'),'RUSTUP_HOME='+str(toolchain/'rustup'),
                'CARGO_BUILD_JOBS=4','RAYON_NUM_THREADS=4','OPENBLAS_NUM_THREADS=1','MALLOC_ARENA_MAX=2',
                'CARGO_TARGET_DIR='+str(target/'target'),'PATH='+str(toolchain/'cargo/bin')+':'+str(python.parent)+':'+os.environ['PATH']]
            result=execute.run_logged([*env,python.parent/'maturin','build','--release','--locked','--offline',
                '--manifest-path',target/'source/fow_rust/Cargo.toml','--interpreter',python,'--out',target/'wheels'],
                out/'build',0,timeout=1200,slot_fd=fd)
            assert result['returncode']==0
            build.unpack(target)
            for path in (target/'native').rglob('*'):
                if path.is_file():generated[str(path.relative_to(ROOT))]=sha(path)
            save(out/'generated-manifest.json',generated)
            # Archive generated source for local independent review; the binary
            # identity remains pinned in the remote pre/post verification.
            import shutil
            shutil.copytree(target/'source',out/'source-snapshot')
            child_plan=out/'child-protocol.json';save(child_plan,plan)
            def run(label,index=None):
                verify();directory=out/label
                command=['env','PYTHONPATH='+os.pathsep.join(map(str,[target/'native',ROOT,ROOT/'vendor/mit-starter'])),
                    'RAYON_NUM_THREADS=4','OPENBLAS_NUM_THREADS=1',python,'-B',
                    ROOT/'benchmarks/suffix_witness/probe_v3.py','--plan',child_plan,'--output',directory]
                command+=['--contracts'] if index is None else ['--index',str(index)]
                result=execute.run_logged(command,directory,0 if index is None else index,
                    timeout=180 if index is None else 240,slot_fd=fd)
                assert result['returncode']==0,(label,result)
                return read(directory/'result.json')
            progress('exact support and resumable-witness contracts')
            contracts=run('contracts');assert contracts['passed'];verify()
            progress('three parallel private-history feasibility comparisons')
            with ThreadPoolExecutor(max_workers=3) as pool:
                futures=[pool.submit(run,'case-'+str(i),i) for i in range(3)]
                results=[future.result() for future in futures]
            comparisons=[]
            for i,result in enumerate(results):
                queue=set(read(out/f'case-{i}/queue-endpoints.json'));candidate=set(read(out/f'case-{i}/witness-endpoints.json'))
                arms={r['arm']:r for r in result['arms']}
                comparisons.append(dict(case=result['case'],queueWorlds=len(queue),witnessWorlds=len(candidate),
                    additionalPublishedWorlds=len(candidate-queue),arms=arms,
                    mechanismPassed=len(candidate)==32 and len(queue)<32 and bool(candidate-queue)))
            save(out/'gate.json',dict(completed=True,integrityPassed=True,comparisons=comparisons,
                passed=any(r['mechanismPassed'] for r in comparisons),newGames=0,
                strengthEvidence=False,automaticGameLaunch=False,defaultChanged=False))
            save(out/'inputs-after.json',verify());failed=False;progress('completed')
        except BaseException as error:
            save(out/'failure.json',dict(error=repr(error)));progress('failed; preserve evidence');raise
        finally:save(out/'terminal.json',dict(failed=failed,seconds=time.monotonic()-started,
            completedAt=datetime.now(timezone.utc).isoformat()))

if __name__=='__main__':main()
