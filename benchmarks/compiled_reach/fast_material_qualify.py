"""Versioned qualification; never resumes or reclassifies failed safety games."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compiled_reach.fast_material import build,patch_source
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.continual_search.startup_admission import audit
from benchmarks.persistent_opponent.package_repair import wire
from benchmarks.submission_composition.study import read,save,sha,unpack

def main(path):
    plan=read(path)
    with compute_slot(plan['id']):
        pins={**plan['hashes'],**plan['remoteHashes']}
        def verify():
            for n,h in pins.items():assert sha(ROOT/n)==h,n
        verify();out=ROOT/plan['output'];out.mkdir();save(out/'protocol.json',plan)
        try:
            work=ROOT/plan['work'];work.mkdir()
            hw=hardware(plan['resources'],4);save(out/'hardware.json',hw)
            lanes=hw['lanes'];assert len(lanes)>=4
            os.sched_setaffinity(0,{c for lane in lanes for c in lane})
            base=ROOT/plan['baseArchive'];unpack(base,work/'original',pins[plan['baseArchive']])
            shutil.copytree(work/'original/correctness/source',work/'source');patch_source(work/'source')
            (out/'memory').mkdir();(out/'parent').mkdir()
            receipt=build(base,work/'source',out/'memory',True)
            parent=build(base,work/'source',out/'parent',False)
            contract=out/'material-contract.json'
            subprocess.run(['taskset','-c',','.join(map(str,lanes[0])),str(ROOT/plan['python']),'-B',
                str(ROOT/'benchmarks/compiled_reach/fast_material_contract.py'),str(out/'memory/package'),str(contract)],
                check=True,timeout=180,cwd=ROOT)
            assert read(contract)['passed']
            slots=out/'qualification-startups';slots.mkdir();(slots/'0').touch()
            def probe(i,case,mode,lane):
                package=work/'original' if mode=='original' else out/('parent' if mode=='parent' else 'memory')/'package'
                dest=out/f'case-{i:02d}-{mode}.json'
                cmd=['taskset','-c',','.join(map(str,lane)),str(ROOT/plan['python']),'-B',
                     str(ROOT/'benchmarks/compiled_reach/fast_material_probe.py'),str(package),str(ROOT/case),mode,str(dest)]
                with dest.with_suffix('.log').open('x') as log:
                    subprocess.run(cmd,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,timeout=180,check=True,
                        env=dict(os.environ,RESEARCH_MEMORY_STARTUP_SLOTS=str(slots),
                                 RESEARCH_MEMORY_STARTUP_LOG=str(dest.with_suffix('.startup.jsonl'))))
                return read(dest)
            modes=plan['modes'];comparisons=[]
            for i,case in enumerate(plan['cases']):
                rows={}
                for offset in range(0,len(modes),4):
                    group=modes[offset:offset+4]
                    with ThreadPoolExecutor(max_workers=4) as pool:
                        pending=[pool.submit(probe,i,case,m,lane) for m,lane in zip(group,lanes)]
                        for m,f in zip(group,pending):rows[m]=f.result()['turn']
                for left,right in [('original','off'),('on','parent'),('seed_deadline','seed_material'),('bp_deadline','bp_material'),('material_off','material_on')]:
                    for key in ('move','iterations','treeNodes','roots','currentWorlds','endpoint','digest'):
                        assert rows[left][key]==rows[right][key],(i,left,right,key)
                    assert rows[left]['kingGuard']['values']==rows[right]['kingGuard']['values']
                comparisons.append(dict(case=case,defaultOffParity=True,memoryComparatorParity=True,
                    cancelledEvaluationMatchesMaterial=True,currentCompletePolicy=True))
                print('qualified initialization case',i,flush=True)
            w=wire(ROOT/plan['python'],out/'memory/package',out/'wire.jsonl',plan['wireSeed'])
            startup=audit(sorted(out.glob('case-*.startup.jsonl')),1)
            assert startup['initializations']==len(modes)*len(plan['cases']) and startup['maximumConcurrentStartup']==1
            assert all(x['error'] is None for x in startup['intervals'])
            save(out/'startup-audit.json',startup);verify()
            save(out/'review.json',dict(passed=True,package=receipt,parent=parent,comparisons=comparisons,
                decisions=len(modes)*len(plan['cases']),materialContract=read(contract),wire=w,strengthEvidence=False))
        except BaseException as error:save(out/'failure.json',dict(error=repr(error)));raise

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    main(p.parse_args().plan.resolve())
