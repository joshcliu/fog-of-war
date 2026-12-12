"""Patch an isolated frozen Rust crate, leaving installed artifacts untouched."""
import argparse
import json
from pathlib import Path
import shutil


def patch(text):
    def replace(old,new):
        nonlocal text
        assert text.count(old)==1,old[:100]
        text=text.replace(old,new)
    replace('    white: bool, capacity: usize, seed: u64, events: Vec<Event>,',
        '    white: bool, capacity: usize, seed: u64, events: Vec<Event>,\n'
        '    fuse_own: bool, fused_attempts: u64, fused_rejections: u64,')
    replace('    fn new(fens: Vec<String>, white: bool, capacity: usize, seed: u64) -> PyResult<Self> {',
        '    #[pyo3(signature = (fens, white, capacity, seed, fuse_own=false))]\n'
        '    fn new(fens: Vec<String>, white: bool, capacity: usize, seed: u64, fuse_own: bool) -> PyResult<Self> {')
    replace('        let mut s=Self{white,capacity,seed,events:Vec::new(),input:Work::new(capacity),',
        '        let mut s=Self{white,capacity,seed,fuse_own,fused_attempts:0,fused_rejections:0,\n'
        '            events:Vec::new(),input:Work::new(capacity),')
    old='''            if compatible {
                if endpoint+1==self.events.len(){self.add_output(pack(&next));self.completions+=1;}
                else{self.add_input(pack(&next),endpoint+1,0);}
            }'''
    new='''            if compatible {
                let mut target=endpoint+1;
                let mut child=next;
                // Only an ALREADY RECEIVED, deterministic own action may be
                // fused. Never infer an opponent action or skip an observation.
                // If this quantum/deadline is exhausted, enqueue the ordinary
                // intermediate state so the completed opponent work is retained.
                if self.fuse_own && target<self.events.len()
                    && self.events[target].own && done<remaining.min(32)
                    && Instant::now()<end {
                    let known=self.events[target].clone();
                    self.fused_attempts+=1;done+=1;
                    if child.turn!=perspective ||
                        !gen_fow_pseudo_legal_moves(&child,perspective).contains(&known.mv) {
                        self.fused_rejections+=1;continue;
                    }
                    let (of,ot,op)=known.mv;
                    let applied=apply_move_to_setup(&child,
                        unsafe {Square::new_unchecked(of as u32)},
                        unsafe {Square::new_unchecked(ot as u32)},role_from_int(op));
                    self.transitions+=1;
                    let ow=[known.masks[0],known.masks[1],known.masks[2],known.masks[3],known.masks[4],known.masks[5]];
                    let ob=[known.masks[6],known.masks[7],known.masks[8],known.masks[9],known.masks[10],known.masks[11]];
                    if !visible_consistent(&applied,perspective,known.vis,&ow,&ob) {
                        self.fused_rejections+=1;continue;
                    }
                    child=applied;target+=1;
                }
                if target==self.events.len(){self.add_output(pack(&child));self.completions+=1;}
                else{self.add_input(pack(&child),target,0);}
            }'''
    replace(old,new)
    replace('    fn batch_stats(&self)->(u64,usize,u64) {(self.batches,self.max_batch,self.deadline_yields)}',
        '    fn batch_stats(&self)->(u64,usize,u64) {(self.batches,self.max_batch,self.deadline_yields)}\n'
        '    fn fusion_stats(&self)->(u64,u64) {(self.fused_attempts,self.fused_rejections)}')
    return text


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text());root=Path(__file__).resolve().parents[2]
    build=root/plan['build'];build.mkdir(exist_ok=False,parents=True)
    source=root/plan['nativeSource'];crate=build/'crate'
    shutil.copytree(source,crate,ignore=shutil.ignore_patterns('target','__pycache__'))
    path=crate/'src/bounded.rs';path.write_text(patch(path.read_text()))
    changed=[str(p.relative_to(crate)) for p in crate.rglob('*')
        if p.is_file() and p.read_bytes()!=(source/p.relative_to(crate)).read_bytes()]
    assert changed==['src/bounded.rs'],changed
    print(json.dumps(dict(changed=changed,defaultEnabled=False,capacity=262144)))
