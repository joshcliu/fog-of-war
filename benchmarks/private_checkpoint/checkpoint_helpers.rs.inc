// Explicit versioned private-belief transport. No evaluator, referee, pointers,
// or engine search/RNG state is represented by this format.
fn checkpoint_error() -> PyErr {
    pyo3::exceptions::PyValueError::new_err("invalid private belief checkpoint")
}
fn checkpoint_hash(bytes: &[u8]) -> u64 {
    bytes.iter().fold(0xcbf29ce484222325u64, |a,b| (a ^ (*b as u64)).wrapping_mul(0x100000001b3))
}
fn checkpoint_u64(out: &mut Vec<u8>, n: u64) { out.extend_from_slice(&n.to_le_bytes()); }
fn checkpoint_pos(out: &mut Vec<u8>, p: &PackedPos) {
    for x in p.board { checkpoint_u64(out,x); }
    checkpoint_u64(out,p.castling);
    checkpoint_u64(out,p.halfmoves as u64); checkpoint_u64(out,p.fullmoves as u64);
    out.push(p.ep); out.push(p.turn_white as u8);
}
struct CheckpointReader<'a> { data: &'a [u8], at: usize }
impl<'a> CheckpointReader<'a> {
    fn take<const N:usize>(&mut self) -> PyResult<[u8;N]> {
        let end=self.at.checked_add(N).ok_or_else(checkpoint_error)?;
        let part=self.data.get(self.at..end).ok_or_else(checkpoint_error)?;
        self.at=end; Ok(part.try_into().unwrap())
    }
    fn byte(&mut self) -> PyResult<u8> { Ok(self.take::<1>()?[0]) }
    fn boolean(&mut self) -> PyResult<bool> {
        match self.byte()? { 0=>Ok(false),1=>Ok(true),_=>Err(checkpoint_error()) }
    }
    fn u64(&mut self) -> PyResult<u64> { Ok(u64::from_le_bytes(self.take()?)) }
    fn count(&mut self, maximum: usize) -> PyResult<usize> {
        let x=self.u64()?; if x>maximum as u64 {return Err(checkpoint_error());} Ok(x as usize)
    }
    fn pos(&mut self) -> PyResult<PackedPos> {
        let board=[self.u64()?,self.u64()?,self.u64()?,self.u64()?];
        if board.iter().any(|w| (0..16).any(|i| (w>>(i*4))&15>12)) {return Err(checkpoint_error());}
        let castling=self.u64()?;
        let halfmoves=self.count(u32::MAX as usize)? as u32;
        let fullmoves=self.count(u32::MAX as usize)? as u32;
        let ep=self.byte()?; let turn_white=self.boolean()?;
        if ep>64 {return Err(checkpoint_error());}
        Ok(PackedPos{board,castling,halfmoves,fullmoves,ep,turn_white})
    }
}

