    // Return one bit per current board, in the same order as get_by_index.
    // Taking &self holds the native borrow throughout this snapshot.
    fn current_attack_planes<'py>(
        &self, py: Python<'py>, endpoint: usize, generation: u64, seconds: f64,
    ) -> PyResult<Option<(bool, usize, Vec<u8>, Bound<'py, pyo3::types::PyBytes>)>> {
        if !seconds.is_finite() || !(0.0..=1.0).contains(&seconds) {
            return Err(pyo3::exceptions::PyValueError::new_err("invalid index time allowance"));
        }
        let end = Instant::now() + Duration::from_secs_f64(seconds);
        let n = self.size();
        if n == 0 || self.transfer.is_some() || self.output_endpoint != endpoint ||
            self.events.len() != endpoint || self.generation != generation || Instant::now() >= end {
            return Ok(None);
        }
        let stride = n.div_ceil(64) * 8;
        let mut planes = vec![0u8; 7 * 64 * stride];
        let mut own = [0u8; 64];
        for (i, position) in self.output.iter().enumerate() {
            if i % 64 == 0 && Instant::now() >= end { return Ok(None); }
            if position.turn_white != self.white {
                return Err(pyo3::exceptions::PyValueError::new_err("inconsistent player to move"));
            }
            let bit = 1u8 << (i % 8);
            for (word_index, &word) in position.board.iter().enumerate() {
                for offset in 0..16 {
                    let square = word_index * 16 + offset;
                    let code = ((word >> (4 * offset)) & 15) as u8;
                    let friendly = code > 0 && (code <= 6) == self.white;
                    let role = if code > 6 { code - 6 } else { code };
                    let known = if friendly { role } else { 0 };
                    if i == 0 { own[square] = known; }
                    else if own[square] != known {
                        return Err(pyo3::exceptions::PyValueError::new_err("inconsistent own pieces"));
                    }
                    if !friendly && code != 0 {
                        let byte = square * stride + i / 8;
                        planes[byte] |= bit;
                        planes[role as usize * 64 * stride + byte] |= bit;
                    }
                }
            }
        }
        if Instant::now() >= end { return Ok(None); }
        let data = pyo3::types::PyBytes::new(py, &planes);
        if Instant::now() >= end { return Ok(None); }
        Ok(Some((self.white, n, own.to_vec(), data)))
    }
