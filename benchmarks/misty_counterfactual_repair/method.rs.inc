    /// Opt-in fixed-profile full-width pass, with opponent path reach and
    /// one accumulated PCFR+ update per information set. Weights retain the
    /// Resolve convention: perspective regrets weighted; opponent unweighted.
    fn equilibrium_pass_reach_weighted(
        &mut self, root_ids: Vec<u32>, perspective_white: bool, weights: Vec<f64>,
    ) -> PyResult<()> {
        if root_ids.len() != weights.len()
            || weights.iter().any(|w| !w.is_finite() || *w < 0.0)
            || root_ids.iter().any(|r| *r as usize >= self.nodes.len()) {
            return Err(pyo3::exceptions::PyValueError::new_err("invalid roots or reach weights"));
        }
        let mut deltas: Vec<Option<EqReachDelta>> =
            (0..self.infosets.len()).map(|_| None).collect();
        for (&root, &w) in root_ids.iter().zip(weights.iter()) {
            let (wr, br) = if perspective_white { (1.0, w) } else { (w, 1.0) };
            eq_traverse_reach(&self.nodes, &self.infosets, &mut deltas,
                root, perspective_white, wr, br)
                .map_err(pyo3::exceptions::PyValueError::new_err)?;
        }
        // No engine mutation occurs before all walks/consistency checks succeed.
        for (iset, delta) in deltas.into_iter().enumerate() {
            if let Some(delta) = delta {
                let info = &mut self.infosets[iset];
                info.visits += delta.visits;
                for (key, change) in delta.actions {
                    let stats = info.actions.entry(key).or_default();
                    stats.regret = (stats.regret + change.regret).max(0.0);
                    stats.last_regret = change.regret;
                    stats.last_strategy = change.last_strategy;
                    stats.visit_count += change.visit_count;
                    stats.value_sum += change.value_sum;
                    stats.value_sq_sum += change.value_sq_sum;
                }
            }
        }
        Ok(())
    }
