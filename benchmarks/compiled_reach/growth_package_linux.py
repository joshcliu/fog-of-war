"""Package-only continuation after completed Linux search qualification."""
import argparse
import json
import os
from pathlib import Path
import resource
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compiled_reach.growth_package_v2 import build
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
        assert read(ROOT/plan['qualification'])['passed']
        hw=hardware(plan['resources'],1);save(out/'hardware.json',hw)
        os.sched_setaffinity(0,hw['lanes'][0])
        resource.setrlimit(resource.RLIMIT_AS,(8*1024**3,8*1024**3))
        receipts={}
        try:
            for arm in ('fixed','growth'):
                receipt=build(ROOT/plan['parentArchive'],ROOT/plan['source'],out,arm)
                if arm=='fixed':
                    assert receipt['sha256']==plan['priorFixedArchiveSha256']
                receipt['wire']=wire(ROOT/plan['python'],out/arm/'package',out/(arm+'-wire.jsonl'),plan['wireSeed'])
                row,=map(json.loads,(out/(arm+'-wire.jsonl')).read_text().splitlines())
                assert row['anytimeSearch']['growth']==(arm=='growth')
                assert row['anytimeSearch']['checkedMove']==row['move']
                receipts[arm]=receipt
            save(out/'packages.json',receipts)
            save(out/'review.json',dict(passed=True,qualification=plan['qualification'],
                 nativeUnchanged=True,priorFixedArchiveIdentical=True,packages=receipts))
        except BaseException as e:
            save(out/'failure.json',dict(error=repr(e)))
            raise


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    main(p.parse_args().plan.resolve())
