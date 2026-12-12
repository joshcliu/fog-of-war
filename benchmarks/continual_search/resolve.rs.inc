    /// Fresh full-width simultaneous PCFR+ update for a continual resolver.
    /// Chance multiplies BOTH players' counterfactual reach. Entrance is an
    /// opponent decision and therefore multiplies only our counterfactual reach.
    /// Values returned are WHITE payoffs under the pre-update fixed profile.
    /// Existing APIs and their semantics remain unchanged.
    fn equilibrium_pass_continual(
        &mut self, root_ids: Vec<u32>, perspective_white: bool,
        chance: Vec<f64>, entrance: Vec<f64>,
    ) -> PyResult<Vec<f64>> {
        if root_ids.is_empty() || root_ids.len() != chance.len() || root_ids.len() != entrance.len()
            || chance.iter().any(|q| !q.is_finite() || *q < 0.0)
            || entrance.iter().any(|p| !p.is_finite() || *p < 0.0 || *p > 1.0)
            || root_ids.iter().any(|r| *r as usize >= self.nodes.len()) {
            return Err(pyo3::exceptions::PyValueError::new_err("invalid continual chance/entrance"));
        }
        // Roots must be disjoint history occurrences, not duplicate weighting.
        let mut seen = std::collections::HashSet::new();
        let mut stack = root_ids.clone();
        while let Some(n) = stack.pop() {
            if !seen.insert(n) {
                return Err(pyo3::exceptions::PyValueError::new_err("overlapping continual histories"));
            }
            stack.extend(self.nodes[n as usize].child_nodes.iter().copied());
        }
        let mut deltas: Vec<Option<EqReachDelta>> = (0..self.infosets.len()).map(|_| None).collect();
        let mut values = Vec::with_capacity(root_ids.len());
        for ((&root, &q), &p) in root_ids.iter().zip(chance.iter()).zip(entrance.iter()) {
            let (wr, br) = if perspective_white { (q, q*p) } else { (q*p, q) };
            values.push(eq_traverse_reach(&self.nodes, &self.infosets, &mut deltas,
                root, perspective_white, wr, br)
                .map_err(pyo3::exceptions::PyValueError::new_err)?);
        }
        // Transactional commit: all traversals and action consistency checks
        // finish before any regret or selection statistic is changed.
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
        Ok(values)
    }
