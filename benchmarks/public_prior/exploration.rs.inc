    /// Opt-in root proposal for EXPANSION ONLY. Regrets, values and the
    /// equilibrium objective are unchanged. A proposal walk temporarily
    /// bypasses KLUSS; the saved keep set is restored before returning.
    /// Mixture zero and the non-exploring role consume the legacy RNG exactly.
    fn select_leaf_with_root_prior(
        &mut self, root_id: u32, exploring_white: bool,
        keys: Vec<u32>, probabilities: Vec<f64>, mixture: f64,
    ) -> PyResult<(Option<u32>, bool, Option<u32>)> {
        let bad = || pyo3::exceptions::PyValueError::new_err("invalid root exploration prior");
        if !mixture.is_finite() || mixture < 0.0 || mixture > 1.0 { return Err(bad()); }
        let root = self.nodes.get(root_id as usize).ok_or_else(bad)?;
        if mixture == 0.0 || root.to_move_white != exploring_white {
            return Ok((self.select_leaf(root_id, exploring_white), false, None));
        }
        if root.is_terminal || root.child_nodes.is_empty() {
            return Ok((self.select_leaf(root_id, exploring_white), false, None));
        }
        if keys.len() != root.child_keys.len() || keys.len() != probabilities.len()
            || probabilities.iter().any(|p| !p.is_finite() || *p <= 0.0) {
            return Err(bad());
        }
        let by_key: FxHashMap<u32, f64> = keys.into_iter().zip(probabilities).collect();
        if by_key.len() != root.child_keys.len()
            || root.child_keys.iter().any(|k| !by_key.contains_key(k)) { return Err(bad()); }
        let total: f64 = by_key.values().sum();
        if !total.is_finite() || total <= 0.0 { return Err(bad()); }
        let probs: Vec<f64> = root.child_keys.iter().map(|k| by_key[k] / total).collect();
        // Finish validation before consuming randomness or changing any state.
        if self.sel_rng.next_f64() >= mixture {
            return Ok((self.select_leaf(root_id, exploring_white), false, None));
        }
        let selected = eq_sample(&probs, &mut self.sel_rng);
        let child = self.nodes[root_id as usize].child_nodes[selected];
        let key = self.nodes[root_id as usize].child_keys[selected];
        let saved_keep = self.kluss_keep.take();
        let leaf = self.select_leaf(child, exploring_white);
        self.kluss_keep = saved_keep;
        Ok((leaf, true, Some(key)))
    }

