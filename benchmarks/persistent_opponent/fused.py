"""Generate a paired traversal preserving the marginal values of both opponent types."""
from benchmarks.opponent_slip.native import replace


def changed(source):
    begin = source.index("fn eq_traverse_root_type(")
    end = source.index("/// Read-only value of a node", begin)
    original = source[begin:end]
    cached = original[original.index("    let iset ="):original.index("    let strategy: Vec<f64>")]
    rust = """
fn eq_traverse_both_types(
    nodes: &[EqNode],
    infosets: &[EqInfoset],
    deltas: &mut [Option<EqReachDelta>],
    node_id: u32,
    perspective_white: bool,
    white_reach: [f64; 2],
    black_reach: [f64; 2],
) -> Result<[f64; 2], String> {
    let node = &nodes[node_id as usize];
    if node.is_terminal { return Ok([node.terminal_val_white; 2]); }
    if node.child_nodes.is_empty() {
        let v = if perspective_white { node.leaf_value } else { -node.leaf_value };
        return Ok([v; 2]);
    }
CACHED_STRATEGY
    let strategic: Vec<f64> = keys.iter().map(|k| entry.actions[k].last_strategy).collect();
    let opponent_turn = node.to_move_white != perspective_white;
    let fitted = if opponent_turn { Some(modeled_strategy(keys, node.to_move_white)) } else { None };
    let fixed = fitted.as_deref().unwrap_or(&strategic);
    let mut children = Vec::with_capacity(keys.len());
    let mut value = [0.0; 2];
    for (i, &child) in node.child_nodes.iter().enumerate() {
        let probabilities = [strategic[i], fixed[i]];
        let mut wr = white_reach;
        let mut br = black_reach;
        let reach = if node.to_move_white { &mut wr } else { &mut br };
        for t in 0..2 { reach[t] *= probabilities[t]; }
        let cv = eq_traverse_both_types(nodes, infosets, deltas, child, perspective_white, wr, br)?;
        for t in 0..2 { value[t] += probabilities[t] * cv[t]; }
        children.push(cv);
    }
    let sign = if node.to_move_white { 1.0 } else { -1.0 };
    let reach = if node.to_move_white { black_reach } else { white_reach };
    let delta = deltas[iset].as_mut().unwrap();
    delta.visits += 1;
    for (i, &k) in keys.iter().enumerate() {
        let stats = delta.actions.get_mut(&k).unwrap();
        for t in 0..2 {
            let cv = children[i][t];
            if t == 0 || !opponent_turn {
                stats.regret += 0.5 * reach[t] * sign * (cv - value[t]);
            }
            let av = sign * cv;
            stats.value_sum += 0.5 * av;
            stats.value_sq_sum += 0.5 * av * av;
        }
        stats.visit_count += 1;
    }
    Ok(value)
}

""".replace("CACHED_STRATEGY", cached.rstrip())
    source = source[:begin]+rust+source[end:]
    start = source.index("                for fixed in [false, true] {")
    stop = source.index("\n            } else {",start)
    return replace(source,source[start:stop],"""                eq_traverse_both_types(&self.nodes, &self.infosets, &mut deltas,
                    root, perspective_white, [wr; 2], [br; 2])
                    .map_err(pyo3::exceptions::PyValueError::new_err)?;""")
