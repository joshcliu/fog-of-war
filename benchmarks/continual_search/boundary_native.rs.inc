    /// Read-only knowledge-order-2 cut and blueprint boundary in native storage.
    /// Current roots are supplied by the separately validated private transition.
    /// Each source entry has explicit chance, White/Black reach and an opaque
    /// exact opponent-sequence identity. No physical-game truth is accepted.
    fn continual_boundary(
        &self, source_roots: Vec<u32>, current: Vec<u32>, side: bool,
        chance: Vec<f64>, white: Vec<f64>, black: Vec<f64>, prefix: Vec<u64>,
    ) -> PyResult<(Vec<u32>, usize, usize,
                   Vec<(u64, Vec<u32>, f64, f64, Vec<f64>, Option<f64>)>)> {
        use pyo3::exceptions::PyValueError;
        let fail = |s: &str| PyValueError::new_err(s.to_string());
        let count = source_roots.len();
        if self.game != GameKind::Chess || count == 0 || current.is_empty()
            || chance.len()!=count || white.len()!=count || black.len()!=count || prefix.len()!=count
            || chance.iter().chain(white.iter()).chain(black.iter())
                .any(|v| !v.is_finite() || *v<0.0 || *v>1.0) {
            return Err(fail("invalid native boundary entries"));
        }
        let n = self.nodes.len();
        let mut reached = vec![false;n];
        let mut depth = vec![0usize;n];
        let mut q = vec![0.0;n]; let mut wr = vec![0.0;n]; let mut br = vec![0.0;n];
        let mut seq: Vec<Vec<(u64,u64)>> = vec![Vec::new();n];
        let mut policies: Vec<Vec<f64>> = vec![Vec::new();n];
        let mut ids = Vec::new();
        let mut todo = Vec::new();
        for k in 0..count {
            let root=source_roots[k] as usize;
            if root>=n || reached[root] { return Err(fail("duplicate or invalid source root")); }
            reached[root]=true; q[root]=chance[k]; wr[root]=white[k]; br[root]=black[k];
            // Separate tag space for pre-root identities and native info/actions.
            seq[root].push((u64::MAX,prefix[k])); todo.push(root);
        }
        let mut identities: FxHashMap<(bool,u64),u32> = FxHashMap::default();
        let mut infos: FxHashMap<u32,(bool,u64)> = FxHashMap::default();
        let mut actions: FxHashMap<u32,Vec<u32>> = FxHashMap::default();
        while let Some(id)=todo.pop() {
            let node=&self.nodes[id]; ids.push(id);
            if !matches!(node.pos,Some(NodePos::Chess(_))) || node.information_cost!=0.0
                || node.cost_perspective.is_some() {
                return Err(fail("boundary requires native chess histories without path costs"));
            }
            let identity=(node.to_move_white,if node.to_move_white {node.hist_white} else {node.hist_black});
            if identities.get(&identity).is_some_and(|v| *v!=node.infoset)
                || infos.get(&node.infoset).is_some_and(|v| *v!=identity) {
                return Err(fail("inconsistent private history identity"));
            }
            identities.insert(identity,node.infoset); infos.insert(node.infoset,identity);
            if node.child_keys.len()!=node.child_nodes.len() {
                return Err(fail("invalid child/action layout"));
            }
            if !node.child_nodes.is_empty() {
                let mut keys=node.child_keys.clone(); keys.sort_unstable();
                if keys.windows(2).any(|w| w[0]==w[1])
                    || actions.get(&node.infoset).is_some_and(|v| *v!=keys) {
                    return Err(fail("inconsistent private action set"));
                }
                actions.insert(node.infoset,keys);
                policies[id]=self.current_strategy(node.infoset,node.child_keys.clone());
            }
            for ((&key,&child),&p) in node.child_keys.iter().zip(node.child_nodes.iter()).zip(policies[id].iter()) {
                let child=child as usize;
                if child>=n || child<=id || reached[child] || !p.is_finite() || p<0.0 {
                    return Err(fail("source must be disjoint native parent-before-child trees"));
                }
                reached[child]=true;depth[child]=depth[id]+1;q[child]=q[id];
                wr[child]=wr[id]*if node.to_move_white {p} else {1.0};
                br[child]=br[id]*if node.to_move_white {1.0} else {p};
                seq[child]=seq[id].clone();
                if node.to_move_white!=side {seq[child].push((node.infoset as u64,key as u64));}
                todo.push(child);
            }
        }
        ids.sort_unstable();
        let frontier: Vec<usize> = ids.iter().copied().filter(|&id|depth[id]==2).collect();
        let frontier_set: FxHashSet<usize> = frontier.iter().copied().collect();
        let current_set: FxHashSet<usize> = current.iter().map(|&r|r as usize).collect();
        if current_set.len()!=current.len() || current_set.iter().any(|r|!frontier_set.contains(r)) {
            return Err(fail("current roots must be distinct depth-two source histories"));
        }
        // Every frontier subtree is disjoint. Both players' identities connect
        // histories, including the player who is not currently acting.
        let mut labels: FxHashMap<(bool,u64),Vec<usize>> = FxHashMap::default();
        let mut subtree: FxHashMap<usize,Vec<usize>> = FxHashMap::default();
        for &root in &frontier {
            let mut stack=vec![root];let mut members=Vec::new();let mut keys=FxHashSet::default();
            while let Some(id)=stack.pop() {
                let node=&self.nodes[id];members.push(id);
                keys.insert((true,node.hist_white));keys.insert((false,node.hist_black));
                stack.extend(node.child_nodes.iter().map(|&c|c as usize));
            }
            for key in keys {labels.entry(key).or_default().push(root);}
            subtree.insert(root,members);
        }
        let mut kept=current_set.clone();
        // Order2 is exactly one graph hop from the current information set.
        for &root in &current_set {
            for &id in &subtree[&root] {
                let node=&self.nodes[id];
                for key in [(true,node.hist_white),(false,node.hist_black)] {
                    kept.extend(labels[&key].iter().copied());
                }
            }
        }
        let mut roots:Vec<usize>=kept.into_iter().collect();roots.sort_unstable();
        let kept_nodes=roots.iter().map(|r|subtree[r].len()).sum();
        let expanded=roots.iter().flat_map(|r|subtree[r].iter())
            .filter(|&&id|!self.nodes[id].child_nodes.is_empty()).count();
        // Bottom-up fixed-profile values. Leaves use the existing evaluator's
        // perspective convention; no repeated recursive value walks.
        let mut values=vec![0.0;n];
        for &id in ids.iter().rev() {
            let node=&self.nodes[id];
            values[id]=if node.child_nodes.is_empty() {
                let v=eq_eval(&self.nodes,&self.infosets,id as u32,side);
                if side {v} else {-v}
            } else {
                node.child_nodes.iter().zip(policies[id].iter()).map(|(&c,&p)|p*values[c as usize]).sum()
            };
            if !values[id].is_finite() {return Err(fail("non-finite blueprint utility"));}
        }
        // Sort by first history occurrence, matching the reference's group order.
        let mut groups:Vec<(u64,Vec<usize>)>=Vec::new();
        let mut group_index:FxHashMap<u64,usize>=FxHashMap::default();
        for &root in &roots {
            let h=if side {self.nodes[root].hist_black} else {self.nodes[root].hist_white};
            let ix=*group_index.entry(h).or_insert_with(|| {groups.push((h,Vec::new()));groups.len()-1});
            groups[ix].1.push(root);
        }
        let mut rows=Vec::new();
        for (hist,members) in groups {
            let first=members[0];let opponent=if side {br[first]} else {wr[first]};
            if members.iter().any(|&r|seq[r]!=seq[first]
                || ((if side {br[r]} else {wr[r]})-opponent).abs()>1e-12*opponent.abs()) {
                return Err(fail("opponent history forgets its entry/action sequence"));
            }
            let mass:Vec<f64>=members.iter().map(|&r|q[r]*if side {wr[r]} else {br[r]}).collect();
            let total:f64=mass.iter().sum();
            let conditional:Vec<f64>=if total>0.0 {mass.iter().map(|p|p/total).collect()} else {Vec::new()};
            let exit=if total>0.0 {Some(members.iter().zip(conditional.iter())
                .map(|(&r,&p)|p*values[r]*if side {-1.0} else {1.0}).sum())} else {None};
            rows.push((hist,members.iter().map(|&r|r as u32).collect(),total,opponent,conditional,exit));
        }
        Ok((roots.into_iter().map(|r|r as u32).collect(),kept_nodes,expanded,rows))
    }
