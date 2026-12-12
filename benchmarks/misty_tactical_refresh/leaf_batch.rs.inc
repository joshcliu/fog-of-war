    /// Optional research operation: replace one complete bounded batch of
    /// unexpanded leaf values without reseeding any shared information set.
    /// Validate ALL cells before the first mutation. Expected old values guard
    /// against stale plans; expanded and terminal nodes may never be replaced.
    fn refresh_leaf_values_atomic(&mut self, updates: Vec<(u32, f64, f64)>) -> PyResult<()> {
        if updates.is_empty() || updates.len() > 128 {
            return Err(pyo3::exceptions::PyValueError::new_err("invalid refresh batch size"));
        }
        let mut seen = std::collections::HashSet::new();
        for &(id, expected, replacement) in &updates {
            let node = self.nodes.get(id as usize).ok_or_else(||
                pyo3::exceptions::PyValueError::new_err("missing refresh leaf"))?;
            if !seen.insert(id) || node.is_terminal || !node.child_nodes.is_empty()
                || !expected.is_finite() || !replacement.is_finite()
                || expected < -1.0 || expected > 1.0
                || replacement < -1.0 || replacement > 1.0
                || node.leaf_value.to_bits() != expected.to_bits() {
                return Err(pyo3::exceptions::PyValueError::new_err("stale or invalid refresh leaf"));
            }
        }
        for (id, _, replacement) in updates {
            self.nodes[id as usize].leaf_value = replacement;
        }
        Ok(())
    }

