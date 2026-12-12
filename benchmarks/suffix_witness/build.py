"""Add a separate native API without modifying the playing enumerator."""
from pathlib import Path
import shutil
from benchmarks.misty_cfr_workspace.build import once, unpack
ROOT=Path(__file__).resolve().parents[2]

def prepare(plan):
    source=ROOT/plan['source'];target=ROOT/plan['build'];target.mkdir(exist_ok=False)
    shutil.copytree(source/'fow_rust',target/'source/fow_rust',
        ignore=shutil.ignore_patterns('target','__pycache__'))
    path=target/'source/fow_rust/src/lib.rs';text=path.read_text()
    text=once(text,'mod bounded;','mod bounded;\nmod suffix_witness;')
    text=once(text,'    m.add_class::<bounded::BoundedBelief>()?;',
        '    m.add_class::<bounded::BoundedBelief>()?;\n    m.add_class::<suffix_witness::SuffixWitness>()?;')
    path.write_text(text)
    shutil.copyfile(ROOT/'benchmarks/suffix_witness/witness.rs',target/'source/fow_rust/src/suffix_witness.rs')
    assert (source/'fow_rust/src/bounded.rs').read_bytes()==(target/'source/fow_rust/src/bounded.rs').read_bytes()
    return dict(defaultChanged=False,controllerIntegrated=False,changed=['src/lib.rs','src/suffix_witness.rs'])
