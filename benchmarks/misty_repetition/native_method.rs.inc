    /// Mark certified repetition draws before the new frontier is evaluated.
    /// Python supplies private-history certificates. Validate the entire batch
    /// before mutation; no seeded/visited subtree or royal terminal is editable.
    fn mark_new_children_draws_atomic(
        &mut self, parent_id: u32, requests: Vec<(u32, String)>,
    ) -> PyResult<()> {
        let bad = || pyo3::exceptions::PyValueError::new_err("nonfresh or invalid draw certificate");
        let parent = self.nodes.get(parent_id as usize).ok_or_else(bad)?;
        if parent.values_seeded || parent.is_terminal || parent.child_nodes.is_empty()
            || requests.is_empty() || requests.len() > 256 { return Err(bad()); }
        let mut seen = FxHashSet::default();
        for (cid, expected_fen) in &requests {
            if !seen.insert(*cid) || !parent.child_nodes.contains(cid) { return Err(bad()); }
            let child = self.nodes.get(*cid as usize).ok_or_else(bad)?;
            if child.values_seeded || child.is_terminal || !child.child_nodes.is_empty()
                || child.cost_perspective.is_some() { return Err(bad()); }
            let packed = match &child.pos {
                Some(NodePos::Chess(p)) => p,
                #[allow(unreachable_patterns)]
                _ => return Err(bad()),
            };
            if node_pos_to_fen(child.pos.as_ref().unwrap()) != *expected_fen { return Err(bad()); }
            let setup = unpack(packed);
            if setup.board.king_of(setup.turn).is_none() { return Err(bad()); }
            let other_king = setup.board.king_of(setup.turn.other()).ok_or_else(bad)?;
            // Arena royal termination precedes threefold repetition.
            if is_square_attacked(&setup.board, other_king, setup.turn, setup.board.occupied()) {
                return Err(bad());
            }
        }
        for (cid, _) in requests {
            let child = &mut self.nodes[cid as usize];
            child.certified_draw = true;
            child.is_terminal = true;
            child.leaf_value = 0.0;
            child.terminal_val_white = 0.0;
        }
        Ok(())
    }

