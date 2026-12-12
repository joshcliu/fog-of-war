"""Isolated exact predicate reordering; no controller or old function changes."""
from pathlib import Path
import shutil
from benchmarks.misty_cfr_workspace.build import once, unpack

ROOT = Path(__file__).resolve().parents[2]


def prepare(plan):
    source=ROOT/plan['source'];target=ROOT/plan['build'];target.mkdir(exist_ok=False)
    for sub in ('fow_rust','src'):
        shutil.copytree(source/sub,target/'source'/sub,
            ignore=shutil.ignore_patterns('target','__pycache__','*.egg-info'))
    path=target/'source/fow_rust/src/lib.rs';text=path.read_text()
    begin=text.index('fn consistent_with_setup(')
    finish=text.index('/// Hot-path observation-consistency check.',begin)
    old=text[begin:finish];assert old.rstrip().endswith('}')
    new=once(old,'fn consistent_with_setup(','fn consistent_with_setup_cheap_first(')
    visible='''    let visible = visible_squares_from_setup(next, perspective);
    if visible != obs_visibility_mask {
        return false;
    }

'''
    new=once(new,visible,'')
    new=once(new,'    true\n}',visible+'    true\n}')
    # Every original conjunct, bitmask and capture test is retained verbatim.
    text=once(text,old,old+'\n'+new);path.write_text(text)
    path=target/'source/fow_rust/src/bounded.rs';text=path.read_text()
    text=once(text,'batches: u64, max_batch: usize, deadline_yields: u64,',
        'batches: u64, max_batch: usize, deadline_yields: u64,\n    cheap_first: bool,')
    text=once(text,'batches:0,max_batch:0,deadline_yields:0};',
        'batches:0,max_batch:0,deadline_yields:0,cheap_first:false};')
    call='''                consistent_with_setup(&next,perspective,prev.board.by_color(perspective).0,ev.vis,
                    w[0],w[1],w[2],w[3],w[4],w[5],b[0],b[1],b[2],b[3],b[4],b[5],ev.cap,ev.landing)'''
    text=once(text,call,'''                if self.cheap_first {
'''+call.replace('consistent_with_setup(', 'consistent_with_setup_cheap_first(')+'''
                } else {
'''+call+'''
                }''')
    methods='''    fn enable_cheap_first(&mut self)->PyResult<()> {
        if !self.events.is_empty() || self.cheap_first {
            return Err(pyo3::exceptions::PyValueError::new_err("enable once before private history"));
        }
        self.cheap_first=true;Ok(())
    }
'''
    text=once(text,'    fn scheduling_stats(&self)->(u64,u64,u64,usize,usize) {',
        methods+'    fn scheduling_stats(&self)->(u64,u64,u64,usize,usize) {')
    path.write_text(text)
    changed=sorted(str(p.relative_to(target/'source')) for p in (target/'source').rglob('*')
        if p.is_file() and p.read_bytes()!=(source/p.relative_to(target/'source')).read_bytes())
    assert changed==['fow_rust/src/bounded.rs','fow_rust/src/lib.rs']
    return dict(changed=changed,defaultChanged=False,controllerIntegrated=False,
        note='Same opponent observation conjunction and work accounting; only predicate execution order changes.')
