//! Pure, bounded immediate-king-risk scan. Not wired into a playing policy.
//! Return no counts on interruption: partial fractions must never choose a move.
use super::*;
use std::time::{Duration, Instant};

#[pyfunction]
pub fn king_risk_counts(
    fens: Vec<String>, moves: Vec<(u8,u8,u8)>, white: bool, seconds: f64,
) -> PyResult<Option<Vec<(u32,u32)>>> {
    if fens.len()>1000 || moves.len()>256 || !seconds.is_finite()
        || !(0.0..=0.05).contains(&seconds)
        || fens.iter().any(|f|f.len()>256)
        || moves.iter().any(|(a,b,p)|*a>63 || *b>63 || !matches!(*p,0|2|3|4|5)) {
        return Err(pyo3::exceptions::PyValueError::new_err("invalid king-risk input or budget"));
    }
    let end=Instant::now()+Duration::from_secs_f64(seconds);
    let side=if white {Color::White} else {Color::Black};
    let mut counts=vec![(0u32,0u32);moves.len()];
    for fen in fens {
        if Instant::now()>=end {return Ok(None);}
        let setup=parse_fen_lenient(&fen)?;
        if setup.turn!=side {
            return Err(pyo3::exceptions::PyValueError::new_err("king-risk side mismatch"));
        }
        let legal=gen_fow_pseudo_legal_moves(&setup,side);
        for (index,mv) in moves.iter().enumerate() {
            if Instant::now()>=end {return Ok(None);}
            if !legal.contains(mv) {continue;}
            let after=apply_move_to_setup(&setup,
                Square::new(mv.0 as u32),Square::new(mv.1 as u32),role_from_int(mv.2));
            counts[index].0+=1;
            // A captured enemy king is a terminal win, not a reply threat.
            if after.board.by_piece((!side).king()).is_empty() {continue;}
            let king=after.board.by_piece(side.king()).first();
            if king.map_or(true,|sq|is_square_attacked(&after.board,sq,!side,after.board.occupied())) {
                counts[index].1+=1;
            }
        }
    }
    if Instant::now()>=end {return Ok(None);}
    Ok(Some(counts))
}
