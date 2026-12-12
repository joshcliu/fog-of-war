// Coordinates are oriented with the decision maker's pawns moving north.
const FOG: u8 = 0;
const EMPTY: u8 = 1;
const PAWN: u8 = 2;
const KNIGHT: u8 = 3;
const BISHOP: u8 = 4;
const ROOK: u8 = 5;
const QUEEN: u8 = 6;
const KING: u8 = 7;
const ENEMY: u8 = 6;

fn step(square: usize, dx: i32, dy: i32) -> Option<usize> {
    let x = (square % 8) as i32 + dx;
    let y = (square / 8) as i32 + dy;
    if (0..8).contains(&x) && (0..8).contains(&y) {
        Some((8 * y + x) as usize)
    } else {
        None
    }
}

fn exposed(board: &[u8; 64], king: usize) -> bool {
    for (dx, dy) in [(1,2),(2,1),(-1,2),(-2,1),(1,-2),(2,-1),(-1,-2),(-2,-1)] {
        if step(king, dx, dy).map(|s| board[s]) == Some(ENEMY + KNIGHT) { return true; }
    }
    for (dx, dy) in [(0,1),(1,1),(1,0),(1,-1),(0,-1),(-1,-1),(-1,0),(-1,1)] {
        let diagonal = dx != 0 && dy != 0;
        let slider = ENEMY + if diagonal { BISHOP } else { ROOK };
        let mut current = king;
        while let Some(sq) = step(current, dx, dy) {
            let cell = board[sq];
            if cell != EMPTY {
                if cell == slider || cell == ENEMY + QUEEN { return true; }
                if current == king && (cell == ENEMY + KING ||
                    (diagonal && dy == 1 && cell == ENEMY + PAWN)) { return true; }
                break; // Fog, like an occupied blocker, ends a certifiably open ray.
            }
            current = sq;
        }
    }
    false
}

pub fn weights(white: bool, visibility: u64, pieces: &[u64], keys: &[u32]) -> Result<Vec<f64>, &'static str> {
    if pieces.len() != 12 || keys.is_empty() { return Err("invalid observation or empty reply menu"); }
    let flip = if white { 0 } else { 56 };
    let mut board = [FOG; 64];
    for s in 0..64 {
        if visibility & (1 << s) != 0 { board[s ^ flip] = EMPTY; }
    }
    let mut occupied = 0;
    for (i, &mask) in pieces.iter().enumerate() {
        if mask & (!visibility | occupied) != 0 { return Err("invalid private piece masks"); }
        occupied |= mask;
        let label = PAWN + (if white { i } else { (i + 6) % 12 }) as u8;
        let mut remaining = mask;
        while remaining != 0 {
            board[(remaining.trailing_zeros() as usize) ^ flip] = label;
            remaining &= remaining - 1;
        }
    }
    let own_king = pieces[if white { 5 } else { 11 }];
    if own_king.count_ones() != 1 { return Err("private reply requires a live own king"); }
    let king = (own_king.trailing_zeros() as usize) ^ flip;
    let mut mass = Vec::with_capacity(keys.len());
    for &key in keys {
        let src = (key as usize & 63) ^ flip;
        let dst = ((key as usize >> 6) & 63) ^ flip;
        let promo = key >> 12;
        let mover = board[src];
        if !(PAWN..=KING).contains(&mover) || (promo != 0 && !(2..=5).contains(&promo)) {
            return Err("invalid represented reply");
        }
        let mut after = board;
        after[src] = EMPTY;
        after[dst] = if promo == 0 { mover } else { promo as u8 + 1 };
        if mover == KING && src.abs_diff(dst) == 2 {
            let (from, to) = if dst > src { (7,5) } else { (0,3) };
            after[from] = EMPTY;
            after[to] = ROOK;
        }
        if mover == PAWN && src % 8 != dst % 8 && board[dst] == EMPTY {
            after[dst.checked_sub(8).ok_or("invalid en passant destination")?] = EMPTY;
        }
        let allowed = board[dst] == ENEMY + KING || !exposed(&after, if mover == KING { dst } else { king });
        mass.push(if allowed { 1.0 } else { 0.0 });
    }
    let total: f64 = mass.iter().sum();
    if total == 0.0 { return Ok(vec![1.0 / keys.len() as f64; keys.len()]); }
    for p in &mut mass { *p /= total; }
    Ok(mass)
}
