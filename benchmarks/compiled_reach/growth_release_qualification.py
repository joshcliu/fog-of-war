"""Qualify the publication evidence repair without rerunning clean diagnostics."""
import argparse
import json
import os
from pathlib import Path
import resource
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compiled_reach.growth_package_v2 import build
from benchmarks.compiled_reach.growth_publication_repair import patch
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.persistent_opponent.package_repair import wire
from benchmarks.submission_composition.study import read,save,sha


def main(path):
    plan=read(path)
    with compute_slot(plan['id']):
        for name,digest in {**plan['hashes'],**plan['remoteHashes']}.items():
            assert sha(ROOT/name)==digest,name
        out=ROOT/plan['output'];out.mkdir()
        save(out/'protocol.json',plan)
        work=ROOT/plan['work'];work.mkdir()
        assert read(ROOT/plan['qualification'])['passed']
        hw=hardware(plan['resources'],1);save(out/'hardware.json',hw)
        os.sched_setaffinity(0,hw['lanes'][0])
        resource.setrlimit(resource.RLIMIT_AS,(8*1024**3,8*1024**3))
        try:
            source=work/'source'
            shutil.copytree(ROOT/plan['baseSource'],source)
            before={str(p.relative_to(source)):sha(p) for p in source.rglob('*.py')}
            patch(source)
            after={str(p.relative_to(source)):sha(p) for p in source.rglob('*.py')}
            assert {p for p in before if before[p]!=after[p]}=={'src/fow_bounded.py'}
            save(work/'patched_sources.json',after);save(out/'patched_sources.json',after)
            for mode in ('guard','expansion','hard','late_commit'):
                dest=out/(mode+'.json')
                with (out/(mode+'.log')).open('x') as log:
                    subprocess.run([ROOT/plan['python'],'-B','benchmarks/compiled_reach/growth_late_fault_probe.py',
                                    path,mode,dest],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=180)
                result=read(dest);assert result['passed'] and result['commitMetadataMatches']
                print(mode,'passed',flush=True)
            receipts={}
            for arm in ('fixed','growth'):
                receipt=build(ROOT/plan['parentArchive'],source,out,arm)
                receipt['wire']=wire(ROOT/plan['python'],out/arm/'package',out/(arm+'-wire.jsonl'),plan['wireSeed'])
                row,=map(json.loads,(out/(arm+'-wire.jsonl')).read_text().splitlines())
                assert row['anytimeSearch']['growth']==(arm=='growth')
                assert row['anytimeSearch']['checkedMove']==row['move']
                receipts[arm]=receipt
                print(arm,'standalone wire passed',flush=True)
            save(out/'packages.json',receipts)
            save(out/'review.json',dict(passed=True,qualification=plan['qualification'],
                nativeUnchanged=True,onlyChangedSource='src/fow_bounded.py',faults=4,packages=receipts))
        except BaseException as e:
            save(out/'failure.json',dict(error=repr(e)))
            raise


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    main(p.parse_args().plan.resolve())
