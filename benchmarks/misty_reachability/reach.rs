//! Necessary reachability bounds, not an opponent policy or posterior.
//! Ignore blockers, permit waiting, and relax castling rights. Pawn promotion
//! changes role in the graph. These relaxations can only retain extra paths.
use super::*;
use std::sync::OnceLock;

pub const HORIZON:usize=4;
#[derive(Clone)]
pub struct Requirement { pub target:usize, pub moves:usize }
type Masks=[u64;6];
type Tables=Vec<Vec<Vec<Masks>>>;
static TABLES:OnceLock<Tables>=OnceLock::new();

fn neighbors(role:usize,square:usize,white:bool)->Vec<usize> {
    let x=(square%8) as i32;let y=(square/8) as i32;let mut out=vec![role*64+square];
    let mut add=|r:usize,a:i32,b:i32| {if (0..8).contains(&a)&&(0..8).contains(&b){out.push(r*64+(b*8+a) as usize);}};
    if role==0 {
        let dy=if white {1}else{-1};
        for dx in -1..=1 {
            if y+dy==if white {7}else{0} {for r in 1..=4 {add(r,x+dx,y+dy);}}
            else {add(0,x+dx,y+dy);}
        }
        if y==if white {1}else{6} {add(0,x,y+2*dy);}
    } else if role==1 {
        for (dx,dy) in [(1,2),(2,1),(-1,2),(-2,1),(1,-2),(2,-1),(-1,-2),(-2,-1)] {add(role,x+dx,y+dy);}
    } else if role==5 {
        for dx in -1..=1 {for dy in -1..=1 {add(role,x+dx,y+dy);}}
        // Optimistic king castling displacement even if rights are absent.
        add(role,x+2,y);add(role,x-2,y);
    } else {
        for (dx,dy) in [(1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)] {
            if (role==2&&(dx==0||dy==0)) || (role==3&&dx!=0&&dy!=0) {continue;}
            for n in 1..8 {add(role,x+dx*n,y+dy*n);}
        }
    }
    out.sort_unstable();out.dedup();out
}

fn tables()->&'static Tables {
    TABLES.get_or_init(|| {
        let mut all=Vec::new();
        for white in [false,true] {
            let graph:Vec<_>=(0..384).map(|s|neighbors(s/64,s%64,white)).collect();
            let mut table=vec![vec![[0u64;6];384];HORIZON+1];
            for origin in 0..384 {
                let mut reached=[false;384];reached[origin]=true;
                for step in 0..=HORIZON {
                    for target in 0..384 {if reached[target] {table[step][target][origin/64]|=1u64<<(origin%64);}}
                    if step<HORIZON {
                        let mut next=reached;
                        for s in 0..384 {if reached[s] {for t in &graph[s] {next[*t]=true;}}}
                        reached=next;
                    }
                }
            }
            all.push(table);
        }
        all
    })
}

pub fn possible(setup:&Setup,white:bool,requirements:&[Requirement])->bool {
    if requirements.is_empty(){return true;}
    let color=if white {Color::White}else{Color::Black};let mut occupied=[0u64;6];
    for (r,mask) in occupied.iter_mut().enumerate(){*mask=setup.board.by_piece(Piece{color,role:role_from_code((r+1) as u8)}).0;}
    for req in requirements {
        let allowed=&tables()[usize::from(white)][req.moves][req.target];
        if !(0..6).any(|r|occupied[r]&allowed[r]!=0){return false;}
    }
    true
}

#[pyfunction]
pub fn relaxed_reachable(fen:&str,white:bool,role:u8,square:u8,moves:usize)->PyResult<bool> {
    if !(1..=6).contains(&role)||square>=64||moves>HORIZON {
        return Err(pyo3::exceptions::PyValueError::new_err("invalid reachability query"));
    }
    let setup=parse_fen_lenient(fen)?;
    Ok(possible(&setup,white,&[Requirement{target:(role as usize-1)*64+square as usize,moves}]))
}
