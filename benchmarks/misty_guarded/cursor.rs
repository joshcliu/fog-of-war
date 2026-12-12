//! Experimental cooperative belief enumerator. Uses the pinned rules, never referee truth.
use super::*;
use std::collections::{BTreeMap, BTreeSet};
use std::cmp::Reverse;
use std::time::{Duration, Instant};

#[derive(Clone)]
struct Event { own: bool, mv: (u8,u8,u8), vis: u64, masks: [u64;12], cap: i32, landing: i32 }
type Key = (u64, usize, PackedPos);
#[derive(Clone, Copy)]
struct Pending { next_move: usize, ticket: u64 }

// Retention and service order are deliberately independent. A work item is a
// suffix of a position's move list, not an entire depth-first subtree. Every
// eighth service picks the oldest retained item; the other seven pick the
// furthest endpoint, FIFO within that endpoint. Requeuing preserves next_move.
struct Work {
    items: BTreeMap<Key, Pending>,
    recent: BTreeSet<(Reverse<usize>, u64, Key)>,
    oldest: BTreeSet<(u64, Key)>,
    capacity: usize, ticket: u64, services: u64, old_services: u64, drops: u64,
}
impl Work {
    fn new(capacity: usize) -> Self {
        Self {items:BTreeMap::new(),recent:BTreeSet::new(),oldest:BTreeSet::new(),
            capacity,ticket:0,services:0,old_services:0,drops:0}
    }
    fn remove(&mut self, key: Key) -> Pending {
        let p=self.items.remove(&key).unwrap();
        assert!(self.recent.remove(&(Reverse(key.1),p.ticket,key)));
        assert!(self.oldest.remove(&(p.ticket,key))); p
    }
    fn insert(&mut self, key: Key, next_move: usize) {
        if let Some(p)=self.items.get_mut(&key) {
            // Two paths to the identical full state/event have suffix-union
            // min(cursor). Keep the older ticket. Some work can repeat, but
            // merging must never silently omit an unexamined successor.
            p.next_move=p.next_move.min(next_move); return;
        }
        let ticket=self.ticket; self.ticket+=1;
        self.items.insert(key,Pending{next_move,ticket});
        self.recent.insert((Reverse(key.1),ticket,key));self.oldest.insert((ticket,key));
        if self.items.len()>self.capacity {
            let key=*self.items.last_key_value().unwrap().0;
            self.remove(key);self.drops+=1;
        }
    }
    fn take(&mut self) -> Option<(Key,usize)> {
        if self.items.is_empty(){return None;}
        let old=self.services%8==7;
        let key=if old {self.oldest.first().unwrap().1} else {self.recent.first().unwrap().2};
        self.services+=1;if old{self.old_services+=1;}
        let p=self.remove(key);Some((key,p.next_move))
    }
    fn audit(&self) -> bool {
        self.items.len()<=self.capacity && self.items.len()==self.recent.len()
            && self.items.len()==self.oldest.len() && self.items.iter().all(|(k,p)|
                self.recent.contains(&(Reverse(k.1),p.ticket,*k)) && self.oldest.contains(&(p.ticket,*k)))
    }
}

#[pyclass]
pub struct BoundedBelief {
    white: bool, capacity: usize, seed: u64, events: Vec<Event>,
    // At most capacity pending continuations and capacity current outputs.
    // No exactness claim after truncation. Index copies are bounded too.
    input: Work, output: BTreeSet<PackedPos>, ranks: BTreeSet<(u64,PackedPos)>,
    transfer: Option<usize>, output_endpoint: usize,
    truncated: bool, generation: u64, transitions: u64, completions: u64,
    batches: u64, max_batch: usize, deadline_yields: u64,
}

impl BoundedBelief {
    fn rank(&self, p: &PackedPos) -> u64 {
        let mut z = hash_packed(p) ^ self.seed;
        z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
        z ^ (z >> 31)
    }
    fn add_input(&mut self, p: PackedPos, endpoint: usize, next_move: usize) {
        self.input.insert((self.rank(&p),endpoint,p),next_move);
        if self.input.drops>0 {self.truncated=true;}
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
    fn step(&mut self, end: Instant, remaining: usize) -> usize {
        // Moving a published endpoint into the pending input is also resumable.
        // A newly arriving observation never forces a monolithic pool copy.
        if let Some(endpoint)=self.transfer {
            if let Some(p)=self.output.pop_first() {
                self.ranks.remove(&(self.rank(&p),p)); self.add_input(p,endpoint,0); return 1;
            }
            self.transfer=None; self.output_endpoint=self.events.len();
        }
        let Some(((_,endpoint,pos),mut next_move))=self.input.take() else {return 1;};
        if endpoint==self.events.len() {
            self.add_output(pos); self.completions+=1; return 1;
        }
        let ev=self.events[endpoint].clone();
        let prev=unpack(&pos);
        let perspective=if self.white {Color::White} else {Color::Black};
        let mover=if ev.own {perspective} else {!perspective};
        if prev.turn!=mover {return 1;}
        // Generate once per bounded quantum, not once per successor. This is
        // one position's list, never a vector of an expanded belief frontier.
        let mut moves=gen_fow_pseudo_legal_moves(&prev,mover);
        if ev.own { moves.retain(|m|*m==ev.mv); }
        if next_move>=moves.len() {return 1;}
        let w=[ev.masks[0],ev.masks[1],ev.masks[2],ev.masks[3],ev.masks[4],ev.masks[5]];
        let b=[ev.masks[6],ev.masks[7],ev.masks[8],ev.masks[9],ev.masks[10],ev.masks[11]];
        // The in-flight parent occupies one pending slot and is protected only
        // for this quantum. Children still undergo ordinary priority retention.
        self.input.capacity=self.capacity-1;
        let mut done=0;self.batches+=1;
        while done<remaining.min(32) && next_move<moves.len() {
            if Instant::now()>=end {self.deadline_yields+=1;break;}
            let (f,t,p)=moves[next_move];
            let from=unsafe {Square::new_unchecked(f as u32)};
            let to=unsafe {Square::new_unchecked(t as u32)};
            let next=apply_move_to_setup(&prev,from,to,role_from_int(p));
            self.transitions+=1;next_move+=1;done+=1;
            let compatible=if ev.own {visible_consistent(&next,perspective,ev.vis,&w,&b)} else {
                consistent_with_setup(&next,perspective,prev.board.by_color(perspective).0,ev.vis,
                    w[0],w[1],w[2],w[3],w[4],w[5],b[0],b[1],b[2],b[3],b[4],b[5],ev.cap,ev.landing)
            };
            if compatible {
                if endpoint+1==self.events.len(){self.add_output(pack(&next));self.completions+=1;}
                else{self.add_input(pack(&next),endpoint+1,0);}
            }
        }
        self.max_batch=self.max_batch.max(done);
        self.input.capacity=self.capacity;
        // Commit the first UNEXAMINED offset even on a deadline. No completed
        // successor is lost or re-examined solely because this slice ended.
        if next_move<moves.len(){self.add_input(pos,endpoint,next_move);}
        done.max(1)
    }
}

#[pymethods]
impl BoundedBelief {
    #[new]
    fn new(fens: Vec<String>, white: bool, capacity: usize, seed: u64) -> PyResult<Self> {
        if capacity==0 || capacity>262144 || fens.len()>262144 {
            return Err(pyo3::exceptions::PyValueError::new_err("invalid belief capacity"));
        }
        let mut s=Self{white,capacity,seed,events:Vec::new(),input:Work::new(capacity),
            output:BTreeSet::new(),ranks:BTreeSet::new(),transfer:None,
            output_endpoint:0,truncated:false,generation:0,transitions:0,completions:0,
            batches:0,max_batch:0,deadline_yields:0};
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
        while done<steps && Instant::now()<end && !self.finished() {done+=self.step(end,steps-done);}
        Ok(done)
    }
    fn finished(&self)->bool {self.transfer.is_none() && self.input.items.is_empty()}
    fn size(&self)->usize {if self.transfer.is_some(){0}else{self.output.len()}}
    fn endpoint(&self)->usize {self.events.len()}
    fn stats(&self)->(usize,usize,usize,bool,bool,u64,u64,u64) {
        (self.input.items.len(),self.size(),0,self.finished(),self.truncated,
         self.generation,self.transitions,self.completions)
    }
    fn scheduling_stats(&self)->(u64,u64,u64,usize,usize) {
        (self.input.services,self.input.old_services,self.input.drops,
         self.input.recent.len(),self.input.oldest.len())
    }
    fn audit_queue(&self)->bool {self.input.audit()}
    fn batch_stats(&self)->(u64,usize,u64) {(self.batches,self.max_batch,self.deadline_yields)}
    #[staticmethod]
    fn scheduling_self_test()->PyResult<(usize,usize)> {
        // Exercise the actual queue, including cursor suffix merging and the
        // starvation bound, without injecting work into a production belief.
        let p=pack(&parse_fen_lenient("4k3/8/8/8/8/8/8/4K3 w - - 0 1")?);
        let mut q=Work::new(16);q.insert((0,0,p),7);
        let mut served_at=0;
        for i in 0..8 {
            q.insert((1,10,p),2);
            let (key,next)=q.take().unwrap();
            if key.1==0 {assert_eq!(next,7);served_at=i+1;break;}
            assert_eq!(key.1,10);assert_eq!(next,2);assert!(q.audit());
        }
        assert_eq!(served_at,8);
        let mut fair=Work::new(16);
        for i in 0..4 {fair.insert((i,i as usize,p),i as usize+1);}
        let mut old_count=0;
        for _ in 0..32 {
            fair.insert((100,100,p),0);
            let (key,next)=fair.take().unwrap();
            if key.1<4 {assert_eq!(next,key.1+1);old_count+=1;}
            assert!(fair.audit());
        }
        assert_eq!(old_count,4);
        let mut merge=Work::new(4);merge.insert((1,1,p),7);merge.insert((1,1,p),2);
        assert_eq!(merge.items.len(),1);assert_eq!(merge.take().unwrap().1,2);
        for i in 0..9 {merge.insert((i,0,p),i as usize);assert!(merge.audit());}
        assert_eq!(merge.drops,5);assert_eq!(merge.items.len(),4);
        while let Some((key,next))=merge.take(){assert!(key.0<4);assert_eq!(next,key.0 as usize);}
        assert!(merge.audit());Ok((served_at,old_count))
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
