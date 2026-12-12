"""Create an isolated verified upstream copy plus the opt-in candidate patch."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_bridge.install import extract_regular, sha


def replace(path, before, after, count=1):
    s = path.read_text()
    if s.count(before) != count:
        raise ValueError(f'upstream patch anchor mismatch: {path}: {before[:80]!r} ({s.count(before)})')
    path.write_text(s.replace(before, after))


def patch(source):
    from benchmarks.misty_coalesced_kluss.build import patch as parent_patch
    parent_patch(source)
    lib = source/'fow_rust/src/lib.rs'
    shutil.copyfile(Path(__file__).with_name('timing.rs'), lib.with_name('native_timing.rs'))
    replace(lib, 'mod bounded;', 'mod bounded;\nmod native_timing;')
    replace(lib, 'm.add_class::<bounded::BoundedBelief>()?;',
        'm.add_class::<bounded::BoundedBelief>()?;\n'
        '    m.add_function(wrap_pyfunction!(native_timing::native_timing_enable, m)?)?;\n'
        '    m.add_function(wrap_pyfunction!(native_timing::native_timing_drain, m)?)?;\n'
        '    m.add_function(wrap_pyfunction!(native_timing::native_timing_fixture, m)?)?;')
    text = lib.read_text()
    a = text.index('    fn expand_node(')
    b = text.index('    /// Attach already-registered children', a)
    block = text[a:b]
    def once(old, new):
        nonlocal block
        assert block.count(old) == 1, old
        block = block.replace(old, new)
    once('    > {', '    > {\n        let _body_timer = native_timing::Span::new(0);')
    once('        let moves = gen_fow_pseudo_legal_moves_pychess_order(&prev_setup);',
        '        let _timer = native_timing::Span::new(1);\n'
        '        let moves = gen_fow_pseudo_legal_moves_pychess_order(&prev_setup);\n        drop(_timer);')
    once('        for (f, t, p) in &moves {',
        '        for (f, t, p) in &moves {\n            let _timer = native_timing::Span::new(2);')
    once('            let next_ow =', '            drop(_timer);\n            let _timer = native_timing::Span::new(3);\n            let next_ow =')
    once('            // Terminal (king-capture)', '            drop(_timer);\n            // Terminal (king-capture)')
    once('            let infoset = self.intern_infoset(child_to_move_white, child_hist_for_to_move);',
        '            let _timer = native_timing::Span::new(4);\n'
        '            let infoset = self.intern_infoset(child_to_move_white, child_hist_for_to_move);\n'
        '            drop(_timer);\n            let _timer = native_timing::Span::new(5);')
    lib.write_text(text[:a]+block+text[b:])
    # Cover every public EqEngine entry, including KLUSS and equilibrium passes.
    import re
    text=lib.read_text()
    start=text.index('#[pymethods]\nimpl EqEngine {')
    end=text.index('\nimpl EqEngine {',start+30)
    section=text[start:end]
    matches=list(re.finditer(r'^    fn (\w+)\(',section,re.M))
    labels=[]
    for m in reversed(matches):
        if m.group(1)=='expand_node':continue  # already instrumented above
        phase=16+len(labels)
        labels.append('eq.'+m.group(1)+'.body')
        brace=section.index('{',m.end())
        section=section[:brace+1]+f'\n        let _native_entry_timer = native_timing::Span::new({phase});'+section[brace+1:]
    lib.write_text(text[:start]+section+text[end:])
    timing=lib.with_name('native_timing.rs')
    src=timing.read_text()
    base=['expand.body','expand.generate','expand.apply','expand.observe','expand.intern','expand.append',
          'belief.advance.body','belief.transfer','belief.take','belief.generate','belief.successors',
          'belief.insert_input','belief.insert_output','belief.sample.body','belief.append.body','fixture']
    allocator_base=len(base)+len(labels)
    all_labels=base+labels+['allocator.alloc','allocator.dealloc','allocator.realloc','allocator.zeroed']
    begin=src.index('const N:');finish=src.index('#[derive',begin)
    src=src[:begin]+f'const N: usize = {len(all_labels)};\nconst LABELS: [&str; N] = '+json.dumps(all_labels)+';\n'+src[finish:]
    src=src.replace('const ALLOCATOR_BASE: usize = 0;',f'const ALLOCATOR_BASE: usize = {allocator_base};')
    timing.write_text(src)
    replace(lib,'static GLOBAL: mimalloc::MiMalloc = mimalloc::MiMalloc;',
        'static GLOBAL: native_timing::TimedAllocator = native_timing::TimedAllocator;')

    cursor = lib.with_name('bounded.rs')
    anchors = [
        ('fn add_input(&mut self, p: PackedPos, endpoint: usize, next_move: usize) {', 11),
        ('fn add_output(&mut self, p: PackedPos) {', 12),
        ('if let Some(endpoint)=self.transfer {', 7),
        ('fn advance(&mut self, seconds: f64, steps: usize) -> PyResult<usize> {', 6),
        ('fn get_by_index(&self, indices: Vec<usize>)->PyResult<Vec<String>> {', 13),
        ('fn append(&mut self, own: bool, mv: (u8,u8,u8), vis: u64, masks: Vec<u64>, cap: i32, landing: i32) -> PyResult<usize> {', 14),
    ]
    for anchor, phase in anchors:
        replace(cursor, anchor, anchor+f'\n        let _body_timer = native_timing::Span::new({phase});')
    replace(cursor, '        let Some(((_,endpoint,pos),mut next_move))=self.input.take() else {return 1;};',
        '        let _timer = native_timing::Span::new(8);\n'
        '        let Some(((_,endpoint,pos),mut next_move))=self.input.take() else {return 1;};\n        drop(_timer);')
    replace(cursor, '        let prev=unpack(&pos);',
        '        let _timer = native_timing::Span::new(9);\n        let prev=unpack(&pos);')
    replace(cursor, '        if next_move>=moves.len()', '        drop(_timer);\n        if next_move>=moves.len()')
    replace(cursor, '        while done<remaining.min(32)',
        '        let _timer = native_timing::Span::new(10);\n        while done<remaining.min(32)')
    replace(cursor, '        self.max_batch=self.max_batch.max(done);',
        '        drop(_timer);\n        self.max_batch=self.max_batch.max(done);')


def main():
    out=Path(sys.argv[1]).absolute();out.mkdir(parents=True,exist_ok=False)
    archive=ROOT/'benchmarks/misty_bridge/upstream-5ba2c31.tar.gz'
    if sha(archive)!='648761e3d8b7ca0186c1ce42545b53d16d6ec738b44ca40d8f2e09651dd4c0f7':
        raise ValueError('upstream archive changed')
    source=out/'source';source.mkdir();extract_regular(archive,source);patch(source)
    old=ROOT/'.build/misty-5ba2c31-v1'
    env=dict(os.environ,CARGO_HOME=str(old/'cargo'),RUSTUP_HOME=str(old/'rustup'),
        CARGO_BUILD_JOBS='2',RAYON_NUM_THREADS='4',OPENBLAS_NUM_THREADS='1',MALLOC_ARENA_MAX='2')
    venv=out/'venv';python=venv/'bin/python';uv=shutil.which('uv')
    subprocess.run([uv,'venv','--python',str(old/'venv/bin/python'),str(venv)],env=env,check=True)
    subprocess.run([uv,'pip','install','--python',str(python),'-r',str(source/'requirements.lock'),
        '-e',str(source),'maturin==1.15.0'],env=env,check=True)
    env['VIRTUAL_ENV']=str(venv);env['PATH']=str(venv/'bin')+os.pathsep+str(old/'cargo/bin')+os.pathsep+env['PATH']
    subprocess.run([str(venv/'bin/maturin'),'develop','--release','--locked'],cwd=source/'fow_rust',env=env,check=True)
    sf=old/'stockfish-release/stockfish/stockfish-ubuntu-x86-64-avx2'
    modules=json.loads(subprocess.check_output([str(python),'-c',
        'import fow_rust,json;from pathlib import Path;print(json.dumps([str(p) for p in Path(fow_rust.__file__).parent.glob("*.so")]))'],text=True))
    locked=[archive,sf,*map(Path,modules),*sorted(Path(__file__).parent.glob('*.py')),*sorted(Path(__file__).parent.glob('*.rs'))]
    locked.extend(p for p in source.rglob('*') if p.is_file() and not any(x in p.parts for x in ('target','__pycache__')) and '.egg-info' not in str(p))
    manifest=dict(python=str(python),stockfish=str(sf),source=str(source),upstreamCommit='5ba2c31e52868ba79e34e3eb2e042e14847ab4a9',
        expectedFilesSha256={str(p.relative_to(ROOT)):sha(p) for p in locked},
        rustVersion=subprocess.check_output([str(old/'cargo/bin/rustc'),'--version'],env=env,text=True).strip())
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps(manifest),flush=True)


if __name__=='__main__':main()
