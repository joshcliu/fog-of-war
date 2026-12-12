"""Opt-in transformation of an isolated RC2 build for the 128-root timing study."""
from benchmarks.misty_tree_refinement.patch import patch as install_refinement
from benchmarks.opponent_slip.native import replace


def install_turn_limit(source):
    install_refinement(source)
    solver = source / "src/fow_chess/cfr/gt_cfr.py"
    text = solver.read_text()
    anchor = "            if len(strategy_history) >= _bounded.MAX_HISTORY:"
    code = """            turn = _bounded.CURRENT
            if getattr(turn, 'growth_frozen', False) and (
                iters_completed >= 608 or time.monotonic() >= turn.search_deadline - 0.4
            ):
                break
"""
    solver.write_text(replace(text, anchor, code + anchor))


def faster_native(text):
    # Reach needs propagation only between internal nodes. Materialize those
    # edges once when compiling the schedule; both value sweeps still visit
    # every edge. Children are indexed by occurrence even for shared subtrees.
    text = replace(text, "    edges: Vec<ReachEdge>,",
                   "    edges: Vec<ReachEdge>,\n    internal: Vec<(usize, usize)>,")
    text = replace(text, "edges:Vec::new(),reach:", "edges:Vec::new(),internal:Vec::new(),reach:")
    anchor = "        self.steps[step].edges=edges;"
    text = replace(text, anchor, """        self.steps[step].internal = edges.iter()
            .filter_map(|edge| edge.child_step.map(|j| (edge.action, j - step - 1)))
            .collect();
""" + anchor)
    text = replace(text, """            for e in &s.edges {
                if let Some(j)=e.child_step {
                    let mut reach=s.reach;
                    reach[actor]*=strategy[e.action].last_strategy;
                    after[j-i-1].reach=reach;
                }
            }""", """            for &(action, offset) in &s.internal {
                let mut reach = s.reach;
                reach[actor] *= strategy[action].last_strategy;
                after[offset].reach = reach;
            }""")
    # Match eq_current_strategy's key order, sum, division and uniform branch.
    return replace(text, """            let strategy = eq_current_strategy(&infos[data.source],keys);
            for (change,p) in data.changes.iter_mut().zip(strategy) {
                *change=ActionStats { last_strategy:p, ..Default::default() };
            }""", """            let info = &infos[data.source];
            let mut total = 0.0;
            for (change, key) in data.changes.iter_mut().zip(keys) {
                let p = info.actions.get(key)
                    .map_or(0.0, |s| (s.regret + s.last_regret).max(0.0));
                *change = ActionStats { last_strategy: p, ..Default::default() };
                total += p;
            }
            if total > 0.0 {
                for change in &mut data.changes { change.last_strategy /= total; }
            } else {
                let uniform = 1.0 / keys.len() as f64;
                for change in &mut data.changes { change.last_strategy = uniform; }
            }""")
