// The schedule owns topology and scratch space, never a saved policy or value.
#[derive(Default)]
struct ReachSchedule {
    roots: Vec<u32>,
    root_steps: Vec<Option<usize>>,
    steps: Vec<ReachStep>,
    postorder: Vec<usize>,
    infos: Vec<ReachInfo>,
}

struct ReachStep {
    owner: bool,
    info: usize,
    edges: Vec<ReachEdge>,
    reach: [f64; 2],
    value: f64,
}

struct ReachEdge {
    action: usize,
    child_step: Option<usize>,
    source_node: usize,
}

struct ReachInfo {
    source: usize,
    first_node: usize,
    changes: Vec<ActionStats>,
    visits: u64,
}

impl ReachSchedule {
    fn build(nodes: &[EqNode], roots: &[u32]) -> Result<Self,String> {
        let mut schedule = Self { roots: roots.to_vec(), ..Self::default() };
        let mut lookup = FxHashMap::default();
        for &root in roots {
            let step = schedule.compile(nodes,root,&mut lookup)?;
            schedule.root_steps.push(step);
        }
        Ok(schedule)
    }

    fn compile(&mut self,nodes: &[EqNode],id: u32,lookup: &mut FxHashMap<u32,usize>)
        -> Result<Option<usize>,String> {
        let node = &nodes[id as usize];
        if node.is_terminal || node.child_nodes.is_empty() { return Ok(None); }
        if node.child_keys.len() != node.child_nodes.len() {
            return Err("inconsistent children and actions".into());
        }
        let index = if let Some(&existing) = lookup.get(&node.infoset) {
            existing
        } else {
            let new_id = self.infos.len();
            let mut seen = FxHashSet::default();
            if node.child_keys.iter().any(|k| !seen.insert(*k)) {
                return Err("duplicate action in information set".into());
            }
            self.infos.push(ReachInfo { source:node.infoset as usize, first_node:id as usize,
                changes:vec![ActionStats::default();node.child_keys.len()], visits:0 });
            lookup.insert(node.infoset,new_id);
            new_id
        };
        let first = &nodes[self.infos[index].first_node];
        if first.to_move_white != node.to_move_white || first.child_keys.len() != node.child_keys.len() {
            return Err("inconsistent owner/actions in information set".into());
        }
        let step = self.steps.len();
        self.steps.push(ReachStep { owner:node.to_move_white, info:index,
            edges:Vec::new(),reach:[0.;2],value:0. });
        let same = first.child_keys == node.child_keys;
        let mut edges = Vec::with_capacity(node.child_keys.len());
        let mut seen = FxHashSet::default();
        for (i,(&key,&child)) in node.child_keys.iter().zip(&node.child_nodes).enumerate() {
            let action = if same { i } else {
                if !seen.insert(key) {return Err("duplicate action in information set".into());}
                first.child_keys.iter().position(|v| *v==key)
                    .ok_or_else(||"inconsistent actions in information set".to_string())?
            };
            let child_step = self.compile(nodes,child,lookup)?;
            edges.push(ReachEdge {action,child_step,source_node:child as usize});
        }
        self.steps[step].edges=edges;
        self.postorder.push(step);
        Ok(Some(step))
    }

    fn pass(&mut self,nodes: &[EqNode],infos: &mut [EqInfoset],white: bool,weights: &[f64]) {
        for data in &mut self.infos {
            let keys = &nodes[data.first_node].child_keys;
            let strategy = eq_current_strategy(&infos[data.source],keys);
            for (change,p) in data.changes.iter_mut().zip(strategy) {
                *change=ActionStats { last_strategy:p, ..Default::default() };
            }
            data.visits=0;
        }
        for (slot,&w) in self.root_steps.iter().zip(weights) {
            if let Some(i)=slot {
                self.steps[*i].reach=if white {[1.,w]} else {[w,1.]};
            }
        }
        // Only internal child occurrences need a reach. Every path gets its own slot.
        for i in 0..self.steps.len() {
            let (prior,after)=self.steps.split_at_mut(i+1);
            let s=&prior[i];
            let actor=if s.owner {0} else {1};
            let strategy=&self.infos[s.info].changes;
            for e in &s.edges {
                if let Some(j)=e.child_step {
                    let mut reach=s.reach;
                    reach[actor]*=strategy[e.action].last_strategy;
                    after[j-i-1].reach=reach;
                }
            }
        }
        for &i in &self.postorder {
            let (prior,after)=self.steps.split_at_mut(i+1);
            let s=&mut prior[i];
            let info=&mut self.infos[s.info];
            let reach=s.reach[if s.owner {1} else {0}];
            let sign=if s.owner {1.} else {-1.};
            let child_value=|edge: &ReachEdge| -> f64 {
                if let Some(j)=edge.child_step { return after[j-i-1].value; }
                let child=&nodes[edge.source_node];
                if child.is_terminal {child.terminal_val_white}
                else if white {child.leaf_value} else {-child.leaf_value}
            };
            s.value=0.;
            for e in &s.edges {
                s.value+=info.changes[e.action].last_strategy*child_value(e);
            }
            info.visits+=1;
            for e in &s.edges {
                let cv=child_value(e);
                let stats=&mut info.changes[e.action];
                let av=sign*cv;
                stats.regret+=reach*sign*(cv-s.value);
                stats.visit_count+=1;
                stats.value_sum+=av;
                stats.value_sq_sum+=av*av;
            }
        }
        for item in &self.infos {
            let info=&mut infos[item.source];
            info.visits+=item.visits;
            for (&key,change) in nodes[item.first_node].child_keys.iter().zip(&item.changes) {
                let stats=info.actions.entry(key).or_default();
                stats.regret=(stats.regret+change.regret).max(0.);
                stats.last_regret=change.regret;
                stats.last_strategy=change.last_strategy;
                stats.visit_count+=change.visit_count;
                stats.value_sum+=change.value_sum;
                stats.value_sq_sum+=change.value_sq_sum;
            }
        }
    }
}
