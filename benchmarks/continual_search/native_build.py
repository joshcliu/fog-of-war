"""Build a separate native architecture extension; frozen bots stay untouched."""
from pathlib import Path
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[2]


def prepare(plan):
    target = ROOT/plan['build']; source = ROOT/plan['source']
    target.mkdir(exist_ok=False)
    for arm in ('parent','candidate'):
        for sub in ('fow_rust','src'):
            shutil.copytree(source/sub,target/arm/'source'/sub,
                ignore=shutil.ignore_patterns('target','__pycache__','*.egg-info'))
    p=target/'candidate/source/fow_rust/src/lib.rs';s=p.read_text()
    assert s.count('struct EqNode {')==1
    s=s.replace('struct EqNode {','#[derive(Clone)]\nstruct EqNode {')
    anchor='    // --- solution / snapshot accessors (read-side, for parity + extraction) ---'
    assert s.count(anchor)==1
    s=s.replace(anchor,(ROOT/'benchmarks/continual_search/fork.rs.inc').read_text()+'\n'+anchor)
    p.write_text(s)


def unpack(target):
    wheels=list((target/'wheels').glob('*.whl'));assert len(wheels)==1
    destination=target/'native';destination.mkdir()
    with zipfile.ZipFile(wheels[0]) as wheel:
        for name in wheel.namelist():assert (destination/name).resolve().is_relative_to(destination.resolve())
        wheel.extractall(destination)
