"""Linux development qualification on the immutable native backend."""
import argparse
from pathlib import Path
import os
import resource
import shutil
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compiled_reach.growth_study_v2 import main as decisions
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.submission_composition.study import read,save,sha,unpack


def main(path):
    plan=read(path)
    with compute_slot(plan['id']+' preparation'):
        for name,digest in {**plan['hashes'],**plan['remoteHashes']}.items():
            assert sha(ROOT/name)==digest,name
        assert read(ROOT/plan['macGate'])['passed']
        parent=ROOT/plan['parentWork']; parent.mkdir()
        unpack(ROOT/plan['parentArchive'],parent/'package',plan['remoteHashes'][plan['parentArchive']])
        shutil.copytree(parent/'package/correctness/source',parent/'refinement')
        (parent/'fast').mkdir()
        (parent/'fast/native').symlink_to(parent/'package/correctness/native',target_is_directory=True)
        hw=hardware(plan['resources'],1);save(parent/'hardware.json',hw)
        os.sched_setaffinity(0,hw['lanes'][0])
        resource.setrlimit(resource.RLIMIT_AS,(8*1024**3,8*1024**3))
    decisions(path)
    # These are research artifacts. Games need a separately frozen protocol
    # containing their resulting hashes; this job never launches matches.
    if read(ROOT/plan['output']/'review.json')['passed']:
        from benchmarks.compiled_reach.growth_package import build
        from benchmarks.persistent_opponent.package_repair import wire
        with compute_slot(plan['id']+' package qualification'):
            out=ROOT/plan['output']
            receipts={}
            for arm in ('fixed','growth'):
                receipt=build(ROOT/plan['parentArchive'],ROOT/plan['work']/'source',out,arm)
                receipt['wire']=wire(ROOT/plan['python'],out/arm/'package',out/(arm+'-wire.jsonl'),plan['wireSeed'])
                row,=map(__import__('json').loads,(out/(arm+'-wire.jsonl')).read_text().splitlines())
                assert row['anytimeSearch']['growth']==(arm=='growth')
                assert row['anytimeSearch']['checkedMove']==row['move']
                receipts[arm]=receipt
            save(out/'packages.json',receipts)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    main(p.parse_args().plan.resolve())
