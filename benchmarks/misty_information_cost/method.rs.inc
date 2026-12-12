    /// Pay an action-dependent information cost once, before seeding any root.
    /// Stored terminal/leaf values already include it; descendants inherit it.
    /// Existing traversal, gadget-value and PUCT readers therefore agree.
    /// This is an auxiliary zero-sum search objective, not a game reward.
    fn set_root_information_costs(
        &mut self, roots: Vec<u32>, costs: Vec<Vec<f64>>, perspective_white: bool,
    ) -> PyResult<()> {
        let bad = || pyo3::exceptions::PyValueError::new_err("invalid or nonfresh root-cost assignment");
        if !matches!(self.game, GameKind::Chess) || roots.is_empty() || roots.len() != costs.len() { return Err(bad()); }
        let mut seen = std::collections::HashSet::new();
        let mut seen_children = std::collections::HashSet::new();
        for (&rid, row) in roots.iter().zip(costs.iter()) {
            let root = self.nodes.get(rid as usize).ok_or_else(bad)?;
            if !seen.insert(rid) || root.root_costs_set || root.cost_perspective.is_some()
                || root.is_terminal || root.to_move_white != perspective_white
                || root.child_nodes.is_empty() || root.child_nodes.len() != row.len()
                || row.iter().any(|v| !v.is_finite() || *v < 0.0 || *v > 1.0)
                || self.infosets[root.infoset as usize].expansion_seeded
                || !self.infosets[root.infoset as usize].actions.is_empty() {
                return Err(bad());
            }
            for &cid in &root.child_nodes {
                let child = self.nodes.get(cid as usize).ok_or_else(bad)?;
                if roots.contains(&cid) || !seen_children.insert(cid)
                    || child.cost_perspective.is_some() || !child.child_nodes.is_empty()
                    || self.infosets[child.infoset as usize].visits != 0 {
                    return Err(bad());
                }
            }
        }
        // No mutation before every root has passed validation.
        for (&rid, row) in roots.iter().zip(costs.iter()) {
            let children = self.nodes[rid as usize].child_nodes.clone();
            for (&cid, &cost) in children.iter().zip(row.iter()) {
                let child = &mut self.nodes[cid as usize];
                child.information_cost = cost;
                child.cost_perspective = Some(perspective_white);
                child.leaf_value -= cost;
                if child.is_terminal {
                    child.terminal_val_white -= if perspective_white { cost } else { -cost };
                }
            }
            self.nodes[rid as usize].root_costs_set = true;
        }
        Ok(())
    }

    fn node_information_cost(&self, node_id: u32) -> Option<f64> {
        self.nodes.get(node_id as usize).map(|n| n.information_cost)
    }
