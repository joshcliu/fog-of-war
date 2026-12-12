"""Extend the qualified native build without modifying its frozen artifacts."""
import hashlib
import json
import os
from pathlib import Path
import shutil

from benchmarks.continual_search.native_build_v7 import unpack


def build(root, plan, out, slot_fd, parallel):
    manifest=json.loads((root/plan['baseManifest']).read_text())
    def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    assert all(sha(root/p)==v for p,v in manifest['hashes'].items())
    target=root/plan['build'];target.mkdir(exist_ok=False)
    base=root/plan['baseBuild']/'candidate'
    for arm in ('parent','candidate'):
        shutil.copytree(base/'source',target/arm/'source',ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copytree(base/'native',target/'parent/native',ignore=shutil.ignore_patterns('__pycache__'))
    source=target/'candidate/source/fow_rust/src/lib.rs';text=source.read_text()
    anchor='    // --- solution / snapshot accessors (read-side, for parity + extraction) ---'
    assert text.count(anchor)==1 and 'fn continual_condition(' not in text
    source.write_text(text.replace(anchor,(root/plan['conditionPatch']).read_text()+'\n'+anchor))
    python=root/plan['python'];folder=target/'candidate'
    command=['env','CARGO_BUILD_JOBS=4','CARGO_TARGET_DIR='+str(folder/'cargo-target'),
             'CARGO_HOME='+str(root/plan['rustBase']/'cargo'),'RUSTUP_HOME='+str(root/plan['rustBase']/'rustup'),
             'PATH='+str(root/plan['rustBase']/'cargo/bin')+os.pathsep+os.environ['PATH'],
             python.parent/'maturin','build','--release','--locked','--offline',
             '--manifest-path',folder/'source/fow_rust/Cargo.toml','--interpreter',python,'--out',folder/'wheels']
    execution=parallel.run_logged(command,out/'build-candidate',0,timeout=plan['buildSeconds'],slot_fd=slot_fd)
    assert execution['returncode']==0,'Native private conditioning build failed'
    unpack(folder)
    pins={str(p.relative_to(root)):sha(p) for arm in ('parent','candidate') for sub in ('source','native')
          for p in (target/arm/sub).rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    assert all(sha(root/p)==v for p,v in manifest['hashes'].items())
    return pins
