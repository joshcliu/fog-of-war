// Injected into the frozen Misty native solver. The model sees the acting side's observation.
static CONTEXT_ON: AtomicBool = AtomicBool::new(false);
static CONTEXT_USED: AtomicUsize = AtomicUsize::new(0);
static CONTEXT_MISSING: AtomicUsize = AtomicUsize::new(0);
const RESPONSE_HEAD: [f64; 1620] = [CONTEXT_WEIGHTS];

fn private_response(white: bool, visibility: u64, pieces: &[u64], keys: &[u32]) -> PyResult<Vec<f64>> {
    let invalid = || pyo3::exceptions::PyValueError::new_err("invalid private board or move menu");
    if pieces.len() != 12 || keys.is_empty() { return Err(invalid()); }
    let flip = if white { 0 } else { 56 };
    let mut board = [12usize; 64]; // Fog. Index 13 is visible and empty, 14 is off-board.
    let mut occupied = 0u64;
    for s in 0..64 {
        if (visibility >> s) & 1 == 1 { board[s ^ flip] = 13; }
    }
    for (piece, &mask) in pieces.iter().enumerate() {
        if mask & (!visibility | occupied) != 0 { return Err(invalid()); }
        occupied |= mask;
        let mut pending = mask;
        while pending != 0 {
            let sq = pending.trailing_zeros() as usize;
            pending &= pending - 1;
            board[sq ^ flip] = if white { piece } else { (piece + 6) % 12 };
        }
    }
    let mut logmass = Vec::with_capacity(keys.len());
    for &key in keys {
        let src = (key as usize & 63) ^ flip;
        let dst = ((key as usize >> 6) & 63) ^ flip;
        let mover = board[src];
        if mover >= 6 { return Err(invalid()); }
        let mut score = ROOT_TYPE_ODDS[src + 64*dst].ln();
        for (anchor, center) in [src, dst].iter().copied().enumerate() {
            for j in 0..9 {
                let x = (center % 8 + j % 3) as i32 - 1;
                let y = (center / 8 + j / 3) as i32 - 1;
                let token = if (0..8).contains(&x) && (0..8).contains(&y) {
                    board[(8*y+x) as usize]
                } else { 14 };
                score += RESPONSE_HEAD[((2*mover+anchor)*9+j)*15+token];
            }
        }
        logmass.push(score);
    }
    let peak = logmass.iter().copied().fold(f64::NEG_INFINITY, f64::max);
    for v in &mut logmass { *v = (*v-peak).exp(); }
    let total: f64 = logmass.iter().sum();
    for v in &mut logmass { *v = 0.95 * *v / total + 0.05 / keys.len() as f64; }
    Ok(logmass)
}

fn response_for(node: &EqNode) -> Vec<f64> {
    if CONTEXT_ON.load(Ordering::Relaxed) {
        if !node.reply.is_empty() {
            CONTEXT_USED.fetch_add(1, Ordering::Relaxed);
            return node.reply.clone();
        }
        CONTEXT_MISSING.fetch_add(1, Ordering::Relaxed);
    }
    modeled_strategy(&node.child_keys, node.to_move_white)
}

