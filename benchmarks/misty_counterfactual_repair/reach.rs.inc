// Experimental fixed-profile full-width counterfactual update. Old methods
// remain byte-for-byte intact. All histories contribute before clipping.
struct EqReachDelta {
    owner_white: bool,
    visits: u64,
    actions: FxHashMap<u32, ActionStats>,
}

fn eq_traverse_reach(
    nodes: &[EqNode],
    infosets: &[EqInfoset],
    deltas: &mut [Option<EqReachDelta>],
    node_id: u32,
    perspective_white: bool,
    white_reach: f64,
    black_reach: f64,
) -> Result<f64, String> {
    let node = &nodes[node_id as usize];
    if node.is_terminal { return Ok(node.terminal_val_white); }
    if node.child_nodes.is_empty() {
        return Ok(if perspective_white { node.leaf_value } else { -node.leaf_value });
    }
    let iset = node.infoset as usize;
    let keys = &node.child_keys;
    if deltas[iset].is_none() {
        let strategy = eq_current_strategy(&infosets[iset], keys);
        let mut actions = FxHashMap::default();
        for (&k, &p) in keys.iter().zip(strategy.iter()) {
            if actions.insert(k, ActionStats { last_strategy: p, ..Default::default() }).is_some() {
                return Err("duplicate action in information set".into());
            }
        }
        deltas[iset] = Some(EqReachDelta {
            owner_white: node.to_move_white, visits: 0, actions,
        });
    }
    let entry = deltas[iset].as_ref().unwrap();
    if entry.owner_white != node.to_move_white || entry.actions.len() != keys.len()
        || keys.iter().any(|k| !entry.actions.contains_key(k)) {
        return Err(format!("inconsistent owner/actions in information set {}", iset));
    }
    let strategy: Vec<f64> = keys.iter().map(|k| entry.actions[k].last_strategy).collect();
    let mut child_values = Vec::with_capacity(keys.len());
    let mut value = 0.0;
    for (i, &child) in node.child_nodes.iter().enumerate() {
        let wr = if node.to_move_white { white_reach * strategy[i] } else { white_reach };
        let br = if node.to_move_white { black_reach } else { black_reach * strategy[i] };
        let cv = eq_traverse_reach(nodes, infosets, deltas, child, perspective_white, wr, br)?;
        child_values.push(cv);
        value += strategy[i] * cv;
    }
    let sign = if node.to_move_white { 1.0 } else { -1.0 };
    let counterfactual_reach = if node.to_move_white { black_reach } else { white_reach };
    let delta = deltas[iset].as_mut().unwrap();
    delta.visits += 1;
    for (i, &k) in keys.iter().enumerate() {
        let av = sign * child_values[i];
        let stats = delta.actions.get_mut(&k).unwrap();
        stats.regret += counterfactual_reach * sign * (child_values[i] - value);
        // Preserve unweighted PUCT bookkeeping; only regret carries reach.
        stats.visit_count += 1;
        stats.value_sum += av;
        stats.value_sq_sum += av * av;
    }
    Ok(value)
}
