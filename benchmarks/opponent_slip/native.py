"""Generate the opt-in solver delta against the pinned Fogitos Rust source."""
def replace(source, before, after):
    if source.count(before) != 1:
        raise ValueError(f"expected exactly one source anchor: {before[:65]}")
    return source.replace(before, after)


def changed(s):
    prefix = """
// The standalone challenger enables this before creating any trees.
static SLIP_ENABLED: AtomicBool = AtomicBool::new(false);
static SLIP_CHANGED: AtomicUsize = AtomicUsize::new(0);
const FREE_OPPONENT: f64 = 0.875;

fn behavior(p: f64, choices: usize, slip: bool) -> f64 {
    if slip { FREE_OPPONENT * p + (1. - FREE_OPPONENT) / choices as f64 } else { p }
}
"""
    s = replace(s, "fn eq_traverse_reach(", prefix+"\nfn eq_traverse_reach(")
    a = s.index("fn eq_traverse_reach(")
    b = s.index("/// Read-only value of a node", a)
    body = s[a:b]
    body = replace(body,"    black_reach: f64,","    black_reach: f64,\n    slip_enabled: bool,")
    body = replace(body,"    let mut value = 0.0;","""    let mut value = 0.0;
    let mut free_value = 0.0;
    let slip = slip_enabled && node.to_move_white != perspective_white;""")
    body = replace(body,"        let wr = if node.to_move_white", """        let prob = behavior(strategy[i], keys.len(), slip);
        let wr = if node.to_move_white""")
    body = replace(body,"white_reach * strategy[i]","white_reach * prob")
    body = replace(body,"black_reach * strategy[i]","black_reach * prob")
    body = replace(body,"perspective_white, wr, br)?","perspective_white, wr, br, slip_enabled)?")
    body = replace(body,"        value += strategy[i] * cv;", """        value += prob * cv;
        if slip { free_value += strategy[i] * cv; }""")
    body = replace(body,"        stats.regret += counterfactual_reach * sign * (child_values[i] - value);","""        let gain = if slip {
            FREE_OPPONENT * (child_values[i] - free_value)
        } else { child_values[i] - value };
        stats.regret += counterfactual_reach * sign * gain;""")
    s = s[:a]+body+s[b:]
    s = replace(s,"eq_eval(nodes: &[EqNode], infosets: &[EqInfoset], node_id: u32, perspective_white: bool)",
                "eq_eval(nodes: &[EqNode], infosets: &[EqInfoset], node_id: u32, perspective_white: bool, slip_enabled: bool)")
    s = replace(s,"value += strategy[i] * eq_eval(nodes, infosets, child, perspective_white);",
                """let p = behavior(strategy[i], strategy.len(), slip_enabled && node.to_move_white != perspective_white);
        value += p * eq_eval(nodes, infosets, child, perspective_white, slip_enabled);""")
    for name in ("c", "r"):
        term = f"eq_eval(&self.nodes, &self.infosets, {name}, perspective_white)"
        s = replace(s,term,term[:-1]+", SLIP_ENABLED.load(Ordering::Relaxed))")
    a = s.index("    fn equilibrium_pass_reach_weighted(")
    b = s.index("    // --- solution / snapshot",a)
    body = s[a:b]
    body = replace(body,"        let mut deltas:", "        let enabled = SLIP_ENABLED.load(Ordering::Relaxed);\n        let mut changed_sets = 0;\n        let mut deltas:")
    body = replace(body,"root, perspective_white, wr, br)","root, perspective_white, wr, br, enabled)")
    body = replace(body, "                info.visits += delta.visits;", """                info.visits += delta.visits;
                if enabled && delta.owner_white != perspective_white && delta.actions.len() > 1 {
                    let uniform = 1.0 / delta.actions.len() as f64;
                    if delta.actions.values().any(|a| (a.last_strategy - uniform).abs() > 1e-10) {
                        changed_sets += 1;
                    }
                }""")
    body = replace(body,"        Ok(())", """        if changed_sets > 0 { SLIP_CHANGED.fetch_add(changed_sets, Ordering::Relaxed); }
        Ok(())""")
    methods = """
    #[staticmethod]
    fn enable_opponent_slip() { SLIP_ENABLED.store(true, Ordering::Relaxed); }

    #[staticmethod]
    fn opponent_slip_changed_sets() -> usize { SLIP_CHANGED.load(Ordering::Relaxed) }

"""
    return s[:a]+body+methods+s[b:]
