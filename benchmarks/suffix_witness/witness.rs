//! Isolated feasibility component: enumerate full private-history witnesses.
//! No intermediate state eviction, controller integration, or posterior claim.
use super::*;
use std::collections::BTreeMap;
use std::time::{Duration, Instant};

type Action = (u8,u8,u8);
#[derive(Clone)]
struct Event { own: bool, mv: Action, vis: u64, masks: [u64;12], cap: i32, landing: i32 }
struct Frame { pos: PackedPos, moves: Vec<Action>, cursor: usize }
struct Lane { root: usize, stack: Vec<Frame>, path: Vec<Action> }

#[pyclass]
pub struct SuffixWitness {
    white: bool, seed: u64, roots: Vec<PackedPos>, events: Vec<Event>,
    lanes: Vec<Lane>, next_root: usize, next_lane: usize, limit: usize,
    outputs: BTreeMap<PackedPos,(usize,Vec<Action>)>,
    started: bool, transitions: u64, services: u64,
}

fn mix(mut z: u64)->u64 {
    z=(z^(z>>30)).wrapping_mul(0xbf58476d1ce4e5b9);
    z=(z^(z>>27)).wrapping_mul(0x94d049bb133111eb);
    z^(z>>31)
}

impl SuffixWitness {
    fn frame(&self,pos:PackedPos,depth:usize)->Frame {
        let setup=unpack(&pos);let ev=&self.events[depth];
        let side=if self.white {Color::White}else{Color::Black};
        let mover=if ev.own {side}else{!side};
        let mut moves=if setup.turn==mover {gen_fow_pseudo_legal_moves(&setup,mover)}else{Vec::new()};
        if ev.own {moves.retain(|m|*m==ev.mv);}
        // Public seed + hypothetical state only. No actual opponent action.
        moves.sort_by_key(|&(f,t,p)| (mix(hash_packed(&pos)^self.seed^
            (u64::from(f)|u64::from(t)<<8|u64::from(p)<<16)),f,t,p));
        Frame{pos,moves,cursor:0}
    }
    fn service(&mut self, lane_index:usize, end:Instant, quota:usize)->usize {
        // Temporarily own a lane so the immutable rules can be called safely.
        let mut lane=std::mem::replace(&mut self.lanes[lane_index],
            Lane{root:0,stack:Vec::new(),path:Vec::new()});
        let mut work=0;
        while work<quota && Instant::now()<end && self.outputs.len()<self.limit {
            if lane.stack.is_empty() {
                if self.next_root==self.roots.len(){break;}
                lane.root=self.next_root;self.next_root+=1;lane.path.clear();
                lane.stack.push(self.frame(self.roots[lane.root],0));work+=1;
                continue;
            }
            let depth=lane.stack.len()-1;
            let frame=lane.stack.last_mut().unwrap();
            if frame.cursor==frame.moves.len() {
                lane.stack.pop();if !lane.path.is_empty(){lane.path.pop();}work+=1;continue;
            }
            let action=frame.moves[frame.cursor];frame.cursor+=1;
            let prev=unpack(&frame.pos);let (f,t,p)=action;
            let next=apply_move_to_setup(&prev,unsafe{Square::new_unchecked(f as u32)},
                unsafe{Square::new_unchecked(t as u32)},role_from_int(p));
            self.transitions+=1;work+=1;
            let ev=&self.events[depth];let side=if self.white{Color::White}else{Color::Black};
            let w=[ev.masks[0],ev.masks[1],ev.masks[2],ev.masks[3],ev.masks[4],ev.masks[5]];
            let b=[ev.masks[6],ev.masks[7],ev.masks[8],ev.masks[9],ev.masks[10],ev.masks[11]];
            let compatible=if ev.own {visible_consistent(&next,side,ev.vis,&w,&b)}else{
                consistent_with_setup(&next,side,prev.board.by_color(side).0,ev.vis,
                    w[0],w[1],w[2],w[3],w[4],w[5],b[0],b[1],b[2],b[3],b[4],b[5],ev.cap,ev.landing)};
            if !compatible {continue;}
            if depth+1==self.events.len() {
                let mut path=lane.path.clone();path.push(action);
                self.outputs.entry(pack(&next)).or_insert((lane.root,path));
            }else{
                lane.path.push(action);lane.stack.push(self.frame(pack(&next),depth+1));
            }
        }
        self.lanes[lane_index]=lane;self.services+=1;work
    }
}

#[pymethods]
impl SuffixWitness {
    #[new]
    fn new(fens:Vec<String>,white:bool,seed:u64,lanes:usize,limit:usize)->PyResult<Self> {
        if fens.is_empty()||fens.len()>262144||lanes==0||lanes>64||limit==0||limit>4096 {
            return Err(pyo3::exceptions::PyValueError::new_err("invalid witness bounds"));
        }
        let mut roots=fens.iter().map(|f|parse_fen_lenient(f).map(|p|pack(&p)))
            .collect::<PyResult<Vec<_>>>()?;
        roots.sort_unstable();roots.dedup();
        roots.sort_by_key(|p|(mix(hash_packed(p)^seed),*p));
        Ok(Self{white,seed,roots,events:Vec::new(),lanes:(0..lanes).map(|_|Lane{
            root:0,stack:Vec::new(),path:Vec::new()}).collect(),next_root:0,next_lane:0,
            limit,outputs:BTreeMap::new(),started:false,transitions:0,services:0})
    }
    fn append(&mut self,own:bool,mv:Action,vis:u64,masks:Vec<u64>,cap:i32,landing:i32)->PyResult<()> {
        if self.started||masks.len()!=12||self.events.len()>=128||cap< -1||cap>63||landing< -1||landing>63 {
            return Err(pyo3::exceptions::PyValueError::new_err("invalid or frozen witness ledger"));
        }
        self.events.push(Event{own,mv,vis,masks:masks.try_into().unwrap(),cap,landing});Ok(())
    }
    fn advance(&mut self,seconds:f64,steps:usize)->PyResult<usize> {
        if !seconds.is_finite()||seconds<0.||seconds>1.||steps>2000000||self.events.is_empty() {
            return Err(pyo3::exceptions::PyValueError::new_err("invalid witness slice"));
        }
        // Even zero-time calls lock the ledger; no hidden state reset on resume.
        self.started=true;let end=Instant::now()+Duration::from_secs_f64(seconds);
        let mut work=0;
        while work<steps&&Instant::now()<end&&!self.finished()&&self.outputs.len()<self.limit {
            let index=self.next_lane;self.next_lane=(index+1)%self.lanes.len();
            work+=self.service(index,end,32.min(steps-work));
        }
        Ok(work)
    }
    fn finished(&self)->bool {self.next_root==self.roots.len()&&self.lanes.iter().all(|l|l.stack.is_empty())}
    fn size(&self)->usize {self.outputs.len()}
    fn stats(&self)->(u64,u64,usize,usize,usize,bool) {
        (self.transitions,self.services,self.next_root,self.roots.len(),
         self.lanes.iter().map(|l|l.stack.len()).sum(),self.finished())
    }
    fn witnesses(&self)->Vec<(String,String,Vec<Action>)> {
        self.outputs.iter().map(|(p,(root,path))|(Fen(unpack(p)).to_string(),
            Fen(unpack(&self.roots[*root])).to_string(),path.clone())).collect()
    }
}
