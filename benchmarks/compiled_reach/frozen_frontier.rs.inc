    /// Restrict only interior actions with a same-infoset, pointwise better leaf alternative.
    fn freeze_frontier_dominance(&mut self, roots: Vec<u32>, white: bool) -> PyResult<usize> {
        if !self.saved_frontier_edges.is_empty() {
            return Err(pyo3::exceptions::PyValueError::new_err("frontier already frozen"));
        }
        let mut protected = FxHashSet::default();
        for root in roots {
            let n=self.nodes.get(root as usize).ok_or_else(||
                pyo3::exceptions::PyValueError::new_err("invalid root"))?;
            protected.insert(n.infoset);
        }
        let mut groups: FxHashMap<u32,Vec<usize>>=FxHashMap::default();
        for (id,node) in self.nodes.iter().enumerate() {
            if !node.child_keys.is_empty() && !protected.contains(&node.infoset) {
                groups.entry(node.infoset).or_default().push(id);
            }
        }
        let mut count=0;
        for ids in groups.values() {
            let first=&self.nodes[ids[0]];
            let mut columns: FxHashMap<u32,Vec<f64>>=FxHashMap::default();
            for &id in ids {
                let n=&self.nodes[id];
                for (&key,&child) in n.child_keys.iter().zip(&n.child_nodes) {
                    let c=&self.nodes[child as usize];
                    if !c.is_terminal && !c.child_keys.is_empty() {continue;}
                    let value=if c.is_terminal {c.terminal_val_white} else if white {c.leaf_value} else {-c.leaf_value};
                    if value.is_finite() {
                        columns.entry(key).or_default().push(if first.to_move_white {value} else {-value});
                    }
                }
            }
            let mut dropped=FxHashSet::default();
            for (&k,values) in &columns {
                if values.len()!=ids.len() {continue;}
                let dominated=columns.iter().any(|(&j,other)| j!=k && other.len()==ids.len() &&
                    other.iter().zip(values).all(|(a,b)|a>=b) &&
                    other.iter().zip(values).any(|(a,b)|a>b));
                if dominated {dropped.insert(k);}
            }
            if dropped.is_empty() {continue;}
            for &id in ids {
                let node=&mut self.nodes[id];
                let keys=std::mem::take(&mut node.child_keys);
                let children=std::mem::take(&mut node.child_nodes);
                let (retained,links)=keys.iter().copied().zip(children.iter().copied())
                    .filter(|(key,_)|!dropped.contains(key)).unzip();
                node.child_keys=retained;
                node.child_nodes=links;
                count+=keys.len()-node.child_keys.len();
                self.saved_frontier_edges.push((id,keys,children));
            }
        }
        if count>0 {self.reach_schedule=None;}
        Ok(count)
    }

    fn restore_frontier_dominance(&mut self) {
        if self.saved_frontier_edges.is_empty() {return;}
        for (id,keys,children) in self.saved_frontier_edges.drain(..) {
            self.nodes[id].child_keys=keys;
            self.nodes[id].child_nodes=children;
        }
        self.reach_schedule=None;
    }

