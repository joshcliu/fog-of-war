"""Add an unused checkpoint API to the exact frozen release source."""
import hashlib
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parents[2]

def prepare(plan):
    target=ROOT/plan['build'];target.mkdir(exist_ok=False)
    with zipfile.ZipFile(ROOT/plan['archive']) as archive:
        for arm in ('parent','candidate'):
            for name in archive.namelist():
                prefix=next((p for p in ('sources/misty/fow_rust/','correctness/source/src/') if name.startswith(p)),None)
                if prefix is None or name.endswith('/'):continue
                rest=Path(name[len(prefix):]);assert not rest.is_absolute() and '..' not in rest.parts
                folder='fow_rust' if prefix.startswith('sources/') else 'src'
                path=target/arm/'source'/folder/rest;path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(archive.read(name))
    path=target/'candidate/source/fow_rust/src/bounded.rs';text=path.read_text()
    anchor='#[pymethods]\nimpl BoundedBelief {';assert text.count(anchor)==1
    helpers=(ROOT/'benchmarks/private_checkpoint/checkpoint_helpers.rs.inc').read_text()
    methods=(ROOT/'benchmarks/private_checkpoint/checkpoint_methods.rs.inc').read_text()
    path.write_text(text.replace(anchor,helpers+'\n'+anchor+'\n'+methods))
    return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in target.rglob('*') if p.is_file()}

def unpack(folder):
    wheels=list((folder/'wheels').glob('*.whl'));assert len(wheels)==1
    native=folder/'native';native.mkdir()
    with zipfile.ZipFile(wheels[0]) as archive:
        for name in archive.namelist():assert (native/name).resolve().is_relative_to(native.resolve())
        archive.extractall(native)
