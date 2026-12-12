//! Experimental cooperative belief enumerator. Uses the pinned rules, never referee truth.
use super::*;
use std::collections::BTreeSet;
use std::time::{Duration, Instant};

#[derive(Clone)]
struct Event { own: bool, mv: (u8,u8,u8), vis: u64, masks: [u64;12], cap: i32, landing: i32 }
#[derive(Clone)]
struct Frame { pos: PackedPos, event: usize, next_move: usize }

#[pyclass]
pub struct BoundedBelief {
    white: bool, capacity: usize, seed: u64, events: Vec<Event>,
    // At most capacity input seeds and capacity current outputs. Retention is
    // priority sampling, NOT a posterior and NOT a claim of exhaustive coverage.
    input: BTreeSet<(u64,usize,PackedPos)>, output: BTreeSet<PackedPos>,
    ranks: BTreeSet<(u64,PackedPos)>, stack: Vec<Frame>,
    transfer: Option<usize>, output_endpoint: usize,
    truncated: bool, generation: u64, transitions: u64, completions: u64,
}

impl BoundedBelief {
    fn rank(&self, p: &PackedPos) -> u64 {
        let mut z = hash_packed(p) ^ self.seed;
        z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
        z ^ (z >> 31)
    }
    fn add_input(&mut self, p: PackedPos, endpoint: usize) {
        self.input.insert((self.rank(&p),endpoint,p));
        if self.input.len() > self.capacity { self.input.pop_last(); self.truncated=true; }
    }
    fn add_output(&mut self, p: PackedPos) {
        if !self.output.insert(p) { return; }
        self.ranks.insert((self.rank(&p),p));
        if self.output.len() > self.capacity {
            let (_,drop)=self.ranks.pop_last().unwrap();
            self.output.remove(&drop); self.truncated=true;
        }
        self.generation+=1;
    }
    fn step(&mut self) {
        // Moving a published endpoint into the pending input is also resumable.
        // A newly arriving observation never forces a monolithic pool copy.
        if let Some(endpoint)=self.transfer {
            if let Some(p)=self.output.pop_first() {
                self.ranks.remove(&(self.rank(&p),p)); self.add_input(p,endpoint); return;
            }
            self.transfer=None; self.output_endpoint=self.events.len();
        }
        if self.stack.is_empty() {
            if let Some((_,endpoint,p))=self.input.pop_first() {
                self.stack.push(Frame{pos:p,event:endpoint,next_move:0});
            } else { return; }
        }
        let frame=self.stack.last().unwrap().clone();
        if frame.event==self.events.len() {
            self.stack.pop(); self.add_output(frame.pos); self.completions+=1; return;
        }
        let ev=&self.events[frame.event];
        let prev=unpack(&frame.pos);
        let perspective=if self.white {Color::White} else {Color::Black};
        let mover=if ev.own {perspective} else {!perspective};
        if prev.turn!=mover { self.stack.pop(); return; }
        // Reconstruct the small per-position move list. No vector proportional
        // to the complete expansion or to depth*branching is retained.
        let mut moves=gen_fow_pseudo_legal_moves(&prev,mover);
        if ev.own { moves.retain(|m|*m==ev.mv); }
        if frame.next_move>=moves.len() {self.stack.pop();return;}
        self.stack.last_mut().unwrap().next_move+=1;
        let (f,t,p)=moves[frame.next_move];
        let from=unsafe {Square::new_unchecked(f as u32)};
        let to=unsafe {Square::new_unchecked(t as u32)};
        let next=apply_move_to_setup(&prev,from,to,role_from_int(p));
        self.transitions+=1;
        let w=[ev.masks[0],ev.masks[1],ev.masks[2],ev.masks[3],ev.masks[4],ev.masks[5]];
        let b=[ev.masks[6],ev.masks[7],ev.masks[8],ev.masks[9],ev.masks[10],ev.masks[11]];
        let compatible=if ev.own {visible_consistent(&next,perspective,ev.vis,&w,&b)} else {
            consistent_with_setup(&next,perspective,prev.board.by_color(perspective).0,ev.vis,
                w[0],w[1],w[2],w[3],w[4],w[5],b[0],b[1],b[2],b[3],b[4],b[5],ev.cap,ev.landing)
        };
        if compatible {self.stack.push(Frame{pos:pack(&next),event:frame.event+1,next_move:0});}
    }
}

#[pymethods]
impl BoundedBelief {
    #[new]
    fn new(fens: Vec<String>, white: bool, capacity: usize, seed: u64) -> PyResult<Self> {
        if capacity==0 || capacity>262144 || fens.len()>262144 {
            return Err(pyo3::exceptions::PyValueError::new_err("invalid belief capacity"));
        }
        let mut s=Self{white,capacity,seed,events:Vec::new(),input:BTreeSet::new(),
            output:BTreeSet::new(),ranks:BTreeSet::new(),stack:Vec::new(),transfer:None,
            output_endpoint:0,truncated:false,generation:0,transitions:0,completions:0};
        for f in fens {s.add_output(pack(&parse_fen_lenient(&f)?));} Ok(s)
    }
    fn append(&mut self, own: bool, mv: (u8,u8,u8), vis: u64, masks: Vec<u64>, cap: i32, landing: i32) -> PyResult<usize> {
        if masks.len()!=12 || self.events.len()>=1000 || cap < -1 || cap>63 || landing < -1 || landing>63 {
            return Err(pyo3::exceptions::PyValueError::new_err("invalid bounded observation"));
        }
        if self.transfer.is_none() && !self.output.is_empty() {self.transfer=Some(self.output_endpoint);}
        self.events.push(Event{own,mv,vis,masks:masks.try_into().unwrap(),cap,landing});
        if self.transfer.is_none() {self.output_endpoint=self.events.len();}
        self.generation+=1;
        Ok(self.events.len())
    }
    fn advance(&mut self, seconds: f64, steps: usize) -> PyResult<usize> {
        if !seconds.is_finite() || seconds<0. || steps>4096 {
            return Err(pyo3::exceptions::PyValueError::new_err("invalid slice"));
        }
        let end=Instant::now()+Duration::from_secs_f64(seconds.min(1.));
        let mut done=0;
        while done<steps && Instant::now()<end && !self.finished() {self.step();done+=1;}
        Ok(done)
    }
    fn finished(&self)->bool {self.transfer.is_none() && self.input.is_empty() && self.stack.is_empty()}
    fn size(&self)->usize {if self.transfer.is_some(){0}else{self.output.len()}}
    fn endpoint(&self)->usize {self.events.len()}
    fn stats(&self)->(usize,usize,usize,bool,bool,u64,u64,u64) {
        (self.input.len(),self.size(),self.stack.len(),self.finished(),self.truncated,
         self.generation,self.transitions,self.completions)
    }
    fn get_by_index(&self, indices: Vec<usize>)->PyResult<Vec<String>> {
        if indices.len()>262144 || indices.iter().any(|i|*i>=self.size()) {
            return Err(pyo3::exceptions::PyIndexError::new_err("stale or invalid snapshot index"));
        }
        let mut order:Vec<_>=indices.iter().enumerate().map(|(i,j)|(*j,i)).collect(); order.sort();
        let mut out=vec![String::new();indices.len()];let mut cursor=0;
        for (i,p) in self.output.iter().enumerate() {
            while cursor<order.len() && order[cursor].0==i {
                out[order[cursor].1]=Fen(unpack(p)).to_string();cursor+=1;
            }
            if cursor==order.len(){break;}
        } Ok(out)
    }
}
