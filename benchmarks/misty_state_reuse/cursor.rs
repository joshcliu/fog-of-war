//! Strict replay with generation-local, exact transposition reuse.
//! Outputs are witnesses from the supplied checkpoint subset, not a posterior.
use super::*;
use std::collections::{BTreeSet, HashSet, VecDeque};
use std::time::{Duration, Instant};

#[derive(Clone)]
struct ReplayEvent { own: bool, mv: (u8,u8,u8), vis: u64, masks: [u64;12], cap: i32, landing: i32 }
struct Frame { pos: PackedPos, endpoint: usize, moves: Option<Vec<(u8,u8,u8)>>, next_move: usize, checked_events: usize }
impl Frame {
    fn new(pos: PackedPos, endpoint: usize) -> Self {
        Self {pos,endpoint,moves:None,next_move:0,checked_events:usize::MAX}
    }
}

#[pyclass]
pub struct DepthFirstReplay {
    white: bool, capacity: usize, events: Vec<ReplayEvent>, stack: Vec<Frame>,
    output: BTreeSet<PackedPos>, generation: u64, transitions: u64, completions: u64,
    peak_stack: usize, yields: u64,
    reach_prune:bool, requirements:Vec<Vec<super::reach::Requirement>>, reach_checks:u64, reach_rejected:u64,
    // 0 = disabled; 1 = observe duplicates only; 2 = suppress duplicate work.
    reuse_mode:u8, memo_capacity:usize,
    seen:HashSet<(usize,PackedPos),FxBuildHasher>, fifo:VecDeque<(usize,PackedPos)>,
    lookups:u64,hits:u64,skips:u64,evictions:u64,
}

impl DepthFirstReplay {
    fn step(&mut self) -> PyResult<()> {
        let Some(mut frame)=self.stack.pop() else {return Ok(());};
        if frame.endpoint == self.events.len() {
            if self.output.len()>=self.capacity && !self.output.contains(&frame.pos) {
                self.stack.push(frame);
                return Err(pyo3::exceptions::PyRuntimeError::new_err("output capacity; no continuation discarded"));
            }
            self.output.insert(frame.pos);self.completions+=1;self.generation+=1;return Ok(());
        }
        let prev=unpack(&frame.pos);
        if self.reach_prune && frame.checked_events!=self.events.len() {
            self.reach_checks+=1;
            if !super::reach::possible(&prev,!self.white,&self.requirements[frame.endpoint]) {
                self.reach_rejected+=1;return Ok(());
            }
            frame.checked_events=self.events.len();
        }
        let ev=&self.events[frame.endpoint];
        let perspective=if self.white {Color::White} else {Color::Black};
        let mover=if ev.own {perspective} else {!perspective};
        if prev.turn!=mover {return Ok(());}
        if frame.moves.is_none() {
            if self.reuse_mode!=0 {
                self.lookups+=1;
                let key=(frame.endpoint,frame.pos);
                if self.seen.contains(&key) {
                    self.hits+=1;
                    if self.reuse_mode==2 {self.skips+=1;return Ok(());}
                } else {
                    if self.seen.len()>=self.memo_capacity {
                        let old=self.fifo.pop_front().expect("cache FIFO");
                        assert!(self.seen.remove(&old));self.evictions+=1;
                    }
                    self.seen.insert(key);self.fifo.push_back(key);
                }
            }
            // Only fresh frames enter the table. Resuming a partial frame is
            // not a duplicate. Every earlier representative's unfinished
            // descendants remain on the stack; this cursor never prunes them.
            let mut moves=gen_fow_pseudo_legal_moves(&prev,mover);
            if ev.own {moves.retain(|m|*m==ev.mv);}
            frame.moves=Some(moves);
        }
        let moves=frame.moves.as_ref().unwrap();
        if frame.next_move>=moves.len(){return Ok(());}
        let (f,t,p)=moves[frame.next_move];
        let next=apply_move_to_setup(&prev,unsafe {Square::new_unchecked(f as u32)},
            unsafe {Square::new_unchecked(t as u32)},role_from_int(p));
        let w=[ev.masks[0],ev.masks[1],ev.masks[2],ev.masks[3],ev.masks[4],ev.masks[5]];
        let b=[ev.masks[6],ev.masks[7],ev.masks[8],ev.masks[9],ev.masks[10],ev.masks[11]];
        let compatible=if ev.own {visible_consistent(&next,perspective,ev.vis,&w,&b)} else {
            consistent_with_setup(&next,perspective,prev.board.by_color(perspective).0,ev.vis,
                w[0],w[1],w[2],w[3],w[4],w[5],b[0],b[1],b[2],b[3],b[4],b[5],ev.cap,ev.landing)
        };
        let sibling=frame.next_move+1<moves.len();
        let needed=usize::from(sibling)+usize::from(compatible);
        if self.stack.len()+needed>self.capacity {
            self.stack.push(frame); // unexamined offset is unchanged
            return Err(pyo3::exceptions::PyRuntimeError::new_err("stack capacity; no continuation discarded"));
        }
        let endpoint=frame.endpoint+1;
        frame.next_move+=1;self.transitions+=1;
        if sibling {self.stack.push(frame);}
        if compatible {self.stack.push(Frame::new(pack(&next),endpoint));}
        self.peak_stack=self.peak_stack.max(self.stack.len());
        Ok(())
    }
}

#[pymethods]
impl DepthFirstReplay {
    #[new]
    #[pyo3(signature=(fens, white, capacity, seed, reach_prune=false, reuse_mode=0, memo_capacity=8192))]
    fn new(fens: Vec<String>, white: bool, capacity: usize, seed: u64, reach_prune:bool,reuse_mode:u8,memo_capacity:usize) -> PyResult<Self> {
        if capacity==0 || capacity>262144 || fens.len()>capacity {
            return Err(pyo3::exceptions::PyValueError::new_err("invalid replay capacity"));
        }
        if reuse_mode>2 || memo_capacity==0 || memo_capacity>65536 {
            return Err(pyo3::exceptions::PyValueError::new_err("invalid reuse mode/capacity"));
        }
        let mut positions=Vec::new();
        for fen in fens {positions.push(pack(&parse_fen_lenient(&fen)?));}
        positions.sort();positions.dedup();
        positions.sort_by_key(|p| (hash_packed(p)^seed,*p));
        let stack:Vec<_>=positions.into_iter().rev().map(|p|Frame::new(p,0)).collect();
        let peak_stack=stack.len();
        Ok(Self {white,capacity,events:Vec::new(),stack,output:BTreeSet::new(),
            generation:0,transitions:0,completions:0,peak_stack,yields:0,reach_prune,requirements:vec![Vec::new()],reach_checks:0,reach_rejected:0,
            reuse_mode,memo_capacity,seen:HashSet::with_hasher(FxBuildHasher::default()),fifo:VecDeque::new(),lookups:0,hits:0,skips:0,evictions:0})
    }

    fn append(&mut self, own: bool, mv: (u8,u8,u8), vis: u64, masks: Vec<u64>, cap: i32, landing: i32) -> PyResult<usize> {
        if masks.len()!=12 || self.events.len()>=1000 || cap < -1 || cap>63 || landing < -1 || landing>63 {
            return Err(pyo3::exceptions::PyValueError::new_err("invalid replay event"));
        }
        if self.stack.len()+self.output.len()>self.capacity {
            return Err(pyo3::exceptions::PyRuntimeError::new_err("transfer capacity; output and continuations preserved"));
        }
        let endpoint=self.events.len();
        // New private evidence changes the remaining subproblem. Old output
        // leaves are requeued below, and old table entries are invalidated.
        // Failed or interrupted tasks are never certified by this cache.
        self.seen.clear();self.fifo.clear();
        // Published leaves now need the new suffix. They are revisited before
        // the suspended ancestors; none is relabelled as a current output.
        for pos in std::mem::take(&mut self.output).into_iter().rev() {
            self.stack.push(Frame::new(pos,endpoint));
        }
        self.peak_stack=self.peak_stack.max(self.stack.len());
        self.events.push(ReplayEvent{own,mv,vis,masks:masks.try_into().unwrap(),cap,landing});
        self.requirements.push(Vec::new());
        if self.reach_prune {
            let offset=if self.white {6}else{0};
            let observed=self.events.last().unwrap().masks;
            let mut steps=0;
            for origin in (0..self.events.len()).rev() {
                if !self.events[origin].own {steps+=1;}
                if steps>super::reach::HORIZON {break;}
                for role in 0..6 {
                    let mut squares=observed[offset+role];
                    while squares!=0 {
                        let square=squares.trailing_zeros() as usize;squares&=squares-1;
                        let target=role*64+square;
                        if let Some(req)=self.requirements[origin].iter_mut().find(|r|r.target==target) {
                            req.moves=req.moves.min(steps);
                        } else {self.requirements[origin].push(super::reach::Requirement{target,moves:steps});}
                    }
                }
            }
        }
        self.generation+=1;
        Ok(self.events.len())
    }

    fn advance(&mut self, seconds: f64, steps: usize, target: usize) -> PyResult<usize> {
        if !seconds.is_finite() || seconds<0. || steps>4096 || target==0 || target>self.capacity {
            return Err(pyo3::exceptions::PyValueError::new_err("invalid replay slice"));
        }
        if seconds==0. || steps==0 {return Ok(0);}
        let end=Instant::now()+Duration::from_secs_f64(seconds.min(1.));let mut done=0;
        while done<steps && Instant::now()<end && !self.stack.is_empty() && self.output.len()<target {
            self.step()?;done+=1;
        }
        if !self.stack.is_empty() && Instant::now()>=end {self.yields+=1;}
        Ok(done)
    }
    fn pruning_stats(&self)->(u64,u64) {(self.reach_checks,self.reach_rejected)}
    fn reuse_stats(&self)->(u64,u64,u64,u64,usize) {(self.lookups,self.hits,self.skips,self.evictions,self.seen.len())}
    fn size(&self)->usize {self.output.len()}
    fn finished(&self)->bool {self.stack.is_empty()}
    fn endpoint(&self)->usize {self.events.len()}
    fn stats(&self)->(usize,usize,u64,u64,u64,usize,u64) {
        (self.stack.len(),self.output.len(),self.generation,self.transitions,self.completions,self.peak_stack,self.yields)
    }
    fn audit(&self)->bool {
        self.seen.len()<=self.memo_capacity && self.fifo.len()==self.seen.len() &&
        self.stack.len()<=self.capacity && self.output.len()<=self.capacity && self.stack.iter().all(|f|
            f.endpoint<=self.events.len() && f.moves.as_ref().map_or(true,|m|f.next_move<=m.len()))
    }
    fn get_by_index(&self, indices:Vec<usize>)->PyResult<Vec<String>> {
        let mut indices=indices;indices.sort_unstable();indices.dedup();
        if indices.last().is_some_and(|i|*i>=self.output.len()) {
            return Err(pyo3::exceptions::PyIndexError::new_err("replay output index"));
        }
        let mut out=Vec::new();let mut wanted=indices.into_iter().peekable();
        for (i,p) in self.output.iter().enumerate() {
            if wanted.peek()==Some(&i) {
                out.push(Fen(unpack(p)).to_string());wanted.next();
            }
            if wanted.peek().is_none(){break;}
        }
        Ok(out)
    }
}
