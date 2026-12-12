    /// Accumulate equally weighted legal reply probabilities on the requested
    /// sampled boards. The caller can resume a partial sum using the remaining
    /// shuffled indices and the same endpoint/generation.
    fn sampled_reply_mass(
        &self, endpoint: usize, generation: u64, indices: Vec<usize>,
        action: (u8, u8, u8), seconds: f64,
    ) -> PyResult<(usize, usize, Vec<((u8, u8, u8), f64)>)> {
        use pyo3::exceptions::{PyIndexError, PyValueError};
        let allowance = Duration::try_from_secs_f64(seconds)
            .map_err(|_| PyValueError::new_err("invalid time allowance"))?;
        let deadline = Instant::now().checked_add(allowance)
            .ok_or_else(|| PyValueError::new_err("invalid deadline"))?;
        if self.events.len() != endpoint || self.output_endpoint != endpoint ||
                self.generation != generation || self.transfer.is_some() {
            return Err(PyValueError::new_err("stale belief snapshot"));
        }
        if indices.len() > self.size() || indices.iter().any(|i| *i >= self.size()) {
            return Err(PyIndexError::new_err("invalid belief indices"));
        }
        if action.0 >= 64 || action.1 >= 64 || !matches!(action.2, 0 | 2..=5) {
            return Err(PyValueError::new_err("invalid move encoding"));
        }
        if indices.is_empty() || Instant::now() >= deadline {
            return Ok((0, 0, Vec::new()));
        }
        // The native set is ordered. Gather references in one traversal, then
        // score in the caller's random order so a deadline preserves that prefix.
        let mut requested: Vec<_> = indices.iter().copied().zip(0..indices.len()).collect();
        requested.sort_unstable();
        let mut picked = vec![None; indices.len()];
        let mut cursor = 0;
        for (i, packed) in self.output.iter().enumerate() {
            if i % 128 == 0 && Instant::now() >= deadline {
                return Ok((0, 0, Vec::new()));
            }
            while cursor < requested.len() && requested[cursor].0 == i {
                picked[requested[cursor].1] = Some(packed);
                cursor += 1;
            }
            if cursor == requested.len() { break; }
        }
        let mut completed = 0;
        let mut terminal = 0;
        let mut mass = BTreeMap::new();
        for record in picked {
            if Instant::now() >= deadline { break; }
            let setup = unpack(record.ok_or_else(|| PyIndexError::new_err("missing snapshot index"))?);
            let legal = gen_fow_pseudo_legal_moves(&setup, setup.turn);
            if !legal.contains(&action) {
                return Err(PyValueError::new_err("proposed move incompatible with a sampled board"));
            }
            let after = apply_move_to_setup(&setup, Square::new(action.0 as u32),
                Square::new(action.1 as u32), role_from_int(action.2));
            let capturable = match after.board.king_of(after.turn.other()) {
                None => true,
                Some(king) => is_square_attacked(&after.board, king, after.turn, after.board.occupied()),
            };
            if capturable || after.halfmoves >= 100 {
                terminal += 1;
            } else {
                let replies = gen_fow_pseudo_legal_moves(&after, after.turn);
                if replies.is_empty() {
                    terminal += 1;
                } else {
                    let probability = 1.0 / replies.len() as f64;
                    for reply in replies { *mass.entry(reply).or_insert(0.0) += probability; }
                }
            }
            completed += 1;
        }
        Ok((completed, terminal, mass.into_iter().collect()))
    }

