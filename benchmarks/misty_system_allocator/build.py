"""Isolated V8 build differing only in Rust's allocator and its identity getter."""
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.misty_coalesced_kluss import build as parent
from benchmarks.misty_bridge.install import sha
BASE_PATCH=parent.patch

def patch(source):
    BASE_PATCH(source)
    lib=source/'fow_rust/src/lib.rs'
    parent.replace(lib,'static GLOBAL: mimalloc::MiMalloc = mimalloc::MiMalloc;',
        'static GLOBAL: std::alloc::System = std::alloc::System;')
    parent.replace(lib,'/// Hello-world ping; verifies the wheel is loaded.',
        '#[pyfunction]\nfn research_allocator() -> &\'static str { "system" }\n\n'
        '/// Hello-world ping; verifies the wheel is loaded.')
    parent.replace(lib,'m.add_function(wrap_pyfunction!(ping, m)?)?;',
        'm.add_function(wrap_pyfunction!(ping, m)?)?;\n    m.add_function(wrap_pyfunction!(research_allocator, m)?)?;')

def main():
    parent.patch=patch
    parent.main()
    path=Path(sys.argv[1]).absolute()/'manifest.json';m=json.loads(path.read_text())
    m['allocator']='std::alloc::System'
    for p in Path(__file__).parent.glob('*.py'):m['expectedFilesSha256'][str(p.relative_to(ROOT))]=sha(p)
    path.write_text(json.dumps(m,indent=2)+'\n')

if __name__=='__main__':main()
