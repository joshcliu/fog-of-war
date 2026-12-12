"""Qualify measured-memory growth before any fresh games are admitted."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compiled_reach.memory_growth import build, patch_source
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.persistent_opponent.package_repair import wire
from benchmarks.submission_composition.study import read, save, sha, unpack


def main(path):
    plan = read(path)
    with compute_slot(plan['id']):
        pins = {**plan['hashes'], **plan['remoteHashes']}
        def verify():
            for n,h in pins.items(): assert sha(ROOT/n) == h,n
        verify()
        out=ROOT/plan['output'];out.mkdir();save(out/'protocol.json',plan)
        try:
            work=ROOT/plan['work'];work.mkdir()
            hw=hardware(plan['resources'],4);save(out/'hardware.json',hw)
            lanes=hw['lanes'];assert len(lanes)>=4
            os.sched_setaffinity(0,{c for lane in lanes for c in lane})
            parent=ROOT/plan['parentArchive']
            unpack(parent,work/'original',pins[plan['parentArchive']])
            shutil.copytree(work/'original/correctness/source',work/'source')
            patch_source(work/'source')
            receipt=build(parent,work/'source',out)
            assert receipt['sha256']==plan['priorCandidateSha256']
            slots=out/'qualification-startups';slots.mkdir();(slots/'0').touch()
            def probe(i,case,mode,lane):
                package=work/'original' if mode=='original' else out/'package'
                dest=out/f'case-{i:02d}-{mode}.json'
                cmd=['taskset','-c',','.join(map(str,lane)),str(ROOT/plan['python']),'-B',
                     str(ROOT/'benchmarks/compiled_reach/memory_probe_v3.py'),str(package),str(ROOT/case),mode,str(dest)]
                with dest.with_suffix('.log').open('x') as log:
                    subprocess.run(cmd,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,timeout=180,check=True,env=dict(os.environ,
                        RESEARCH_MEMORY_STARTUP_SLOTS=str(slots), RESEARCH_MEMORY_STARTUP_LOG=str(dest.with_suffix('.startup.jsonl'))))
                return read(dest)
            comparisons=[]
            for i,case in enumerate(plan['cases']):
                collected={}
                for modes in [('original','off','on','timed'),('rss','virtual','unreadable','deadline')]:
                    with ThreadPoolExecutor(max_workers=4) as pool:
                        futures=[pool.submit(probe,i,case,m,lane) for m,lane in zip(modes,lanes)]
                        for m,f in zip(modes,futures): collected[m]=f.result()
                collected['critical']=probe(i,case,'critical',lanes[0])
                original=collected['original']['turn']
                for mode in ('off','on'):
                    row=collected[mode]['turn']
                    for key in ('move','iterations','treeNodes','roots','currentWorlds','endpoint','digest'):
                        assert original[key]==row[key],(i,mode,key)
                    assert original['kingGuard']['values']==row['kingGuard']['values']
                comparisons.append(dict(case=case,defaultOffParity=True,unconstrainedFixedWorkParity=True,
                                         pressureFreezesRetainTree=True,deadlineRetainsDecision=True))
                print('qualified memory case',i,flush=True)
            wire_result=wire(ROOT/plan['python'],out/'package',out/'wire.jsonl',plan['wireSeed'])
            from benchmarks.continual_search.startup_admission import audit
            startup=audit(sorted(out.glob('*.startup.jsonl')),1)
            assert startup['initializations']==36 and startup['maximumConcurrentStartup']==1
            save(out/'startup-audit.json',startup)
            verify()
            save(out/'review.json',dict(passed=True,package=receipt,comparisons=comparisons,
                                      wire=wire_result,decisions=36,strengthEvidence=False))
        except BaseException as error:
            save(out/'failure.json',dict(error=repr(error)));raise


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    main(p.parse_args().plan.resolve())
