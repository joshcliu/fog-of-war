"""Qualify the same clock-driven source on the frozen Linux native backend."""
import argparse
from pathlib import Path
import os
import resource
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compiled_reach.deadline_study import main as decisions
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.submission_composition.study import read,save,sha,unpack


def main(path):
    plan=read(path)
    with compute_slot(plan['id']+' preparation'):
        for name,digest in {**plan['hashes'],**plan['remoteHashes']}.items():
            assert sha(ROOT/name)==digest,name
        parent=ROOT/plan['parentWork']
        parent.mkdir()
        unpack(ROOT/plan['parentArchive'],parent/'package',plan['remoteHashes'][plan['parentArchive']])
        shutil.copytree(parent/'package/correctness/source',parent/'refinement')
        (parent/'fast').mkdir()
        (parent/'fast/native').symlink_to(parent/'package/correctness/native',target_is_directory=True)
        hw=hardware(plan['resources'],1)
        save(parent/'hardware.json',hw)
        os.sched_setaffinity(0,hw['lanes'][0])
        resource.setrlimit(resource.RLIMIT_AS,(8*1024**3,8*1024**3))
    decisions(path)
    subprocess.run([sys.executable,'-B',ROOT/'benchmarks/compiled_reach/standby_contracts.py',plan['id']],check=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--plan',type=Path,required=True)
    main(p.parse_args().plan.resolve())
