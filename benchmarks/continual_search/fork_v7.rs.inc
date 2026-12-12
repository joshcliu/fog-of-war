    /// Isolated native continuation: copy complete subtrees and history identity,
    /// but never optimizer state. The caller supplies a validated knowledge
    /// frontier; conditioning and alternate-value construction are separate.
    fn fork_continual(
        &self, roots: Vec<u32>, words: Vec<u32>, index: usize,
    ) -> PyResult<(Self, Vec<(u32, u32)>, Vec<(u32, Vec<u32>, Vec<f64>)>)> {
        use pyo3::exceptions::PyValueError;
        if self.game != GameKind::Chess || roots.is_empty()
            || words.len() != 624 || index > 624 {
            return Err(PyValueError::new_err("invalid continuation configuration"));
        }
        let root_set: FxHashSet<u32> = roots.iter().copied().collect();
        if root_set.len() != roots.len() {
            return Err(PyValueError::new_err("duplicate continuation root"));
        }
        let mut kept: FxHashSet<u32> = FxHashSet::default();
        let mut todo = roots.clone();
        while let Some(id) = todo.pop() {
            if !kept.insert(id) { continue; }
            let n = self.nodes.get(id as usize)
                .ok_or_else(|| PyValueError::new_err("unknown continuation node"))?;
            if !matches!(n.pos, Some(NodePos::Chess(_)))
                || n.information_cost != 0.0 || n.cost_perspective.is_some() {
                return Err(PyValueError::new_err("continuation requires native chess nodes without path costs"));
            }
            for &child in &n.child_nodes {
                // Native histories are allocated parent-before-child. Requiring
                // this also refuses cycles and hand-built graph rewrites.
                if child <= id || root_set.contains(&child) {
                    return Err(PyValueError::new_err("frontier overlaps or tree is not native acyclic history"));
                }
                todo.push(child);
            }
        }
        let mut ids: Vec<u32> = kept.into_iter().collect(); ids.sort_unstable();
        let mapping: FxHashMap<u32,u32> = ids.iter().enumerate()
            .map(|(new,&old)|(old,new as u32)).collect();
        let mut infos: Vec<u32> = ids.iter().map(|&n|self.nodes[n as usize].infoset).collect();
        infos.sort_unstable(); infos.dedup();
        let imap: FxHashMap<u32,u32> = infos.iter().enumerate()
            .map(|(new,&old)|(old,new as u32)).collect();
        let mut next = Self::new(words, index);
        next.private_castling = self.private_castling;
        next.seed_once = self.seed_once;
        next.infosets.resize_with(infos.len(), EqInfoset::default);
        for (&key, &old) in &self.infoset_intern {
            if let Some(&new) = imap.get(&old) { next.infoset_intern.insert(key, new); }
        }
        // Every retained identity must still be interned. New expansion then
        // shares exactly the old private histories, including opponent histories.
        if next.infoset_intern.len() != infos.len() {
            return Err(PyValueError::new_err("missing native information identity"));
        }
        let mut blueprint: Vec<(u32,Vec<u32>,Vec<f64>)> = Vec::new();
        let mut actions: FxHashMap<u32,Vec<u32>> = FxHashMap::default();
        for &old in &ids {
            let source = &self.nodes[old as usize];
            let ni = imap[&source.infoset];
            if !source.child_keys.is_empty() {
                let mut sorted = source.child_keys.clone(); sorted.sort_unstable();
                if let Some(previous) = actions.get(&ni) {
                    if *previous != sorted {
                        return Err(PyValueError::new_err("inconsistent retained information-set actions"));
                    }
                } else {
                    // Preserve summation/action order exactly: sorting before
                    // normalization can change floating-point probabilities.
                    let keys = source.child_keys.clone();
                    let policy = self.current_strategy(source.infoset, keys.clone());
                    blueprint.push((ni, keys, policy));
                    actions.insert(ni, sorted);
                }
            }
            let mut n = source.clone();
            n.infoset = ni;
            n.child_nodes = source.child_nodes.iter().map(|c|mapping[c]).collect();
            let new_id = next.nodes.len() as u32;
            for &child in &n.child_nodes { next.kluss_parent_of.insert(child,new_id); }
            next.nodes.push(n);
        }
        blueprint.sort_by_key(|x|x.0);
        let pairs = ids.iter().map(|&old|(old,mapping[&old])).collect();
        Ok((next,pairs,blueprint))
    }

    /// Audit-only identities; never supplied from referee truth.
    fn continual_history(&self, id: u32) -> Option<(u64,u64)> {
        self.nodes.get(id as usize).map(|n|(n.hist_white,n.hist_black))
    }
