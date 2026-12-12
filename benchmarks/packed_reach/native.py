"""Generate a contiguous, fixed-profile pass against the release Rust source."""
from benchmarks.opponent_slip.native import replace


def changed(source):
    start = source.index("struct EqReachDelta {")
    end = source.index("/// Read-only value of a node", start)
    segment = source[start:end]
    segment = replace(segment, "    actions: FxHashMap<u32, ActionStats>,",
                      "    first_node: u32,\n    actions: Vec<ActionStats>,")
    first = segment.index("        let mut actions = FxHashMap::default();")
    last = segment.index("    let mut child_values", first)
    segment = segment[:first] + """        // Validate the canonical menu once per information set and pass.
        let mut seen = FxHashSet::default();
        if keys.iter().any(|key| !seen.insert(*key)) {
            return Err("duplicate action in information set".into());
        }
        let actions = strategy.into_iter().map(|p| ActionStats {
            last_strategy: p, ..Default::default()
        }).collect();
        deltas[iset] = Some(EqReachDelta {
            owner_white: node.to_move_white, visits: 0, first_node: node_id, actions
        });
    }
    let entry = deltas[iset].as_ref().unwrap();
    let canonical = &nodes[entry.first_node as usize].child_keys;
    if entry.owner_white != node.to_move_white || canonical.len() != keys.len() {
        return Err(format!("inconsistent owner/actions in information set {}", iset));
    }
    // Most histories present the same action order. Unusual orders are legal.
    let mut remap = Vec::new();
    if entry.first_node != node_id && keys != canonical {
        for key in keys {
            let pos = canonical.iter().position(|k| k == key)
                .ok_or_else(|| format!("unexpected action in information set {}", iset))?;
            if remap.contains(&pos) { return Err("duplicate action in information set".into()); }
            remap.push(pos);
        }
    }
""" + segment[last:]
    segment = replace(segment, "        let wr = if node.to_move_white",
                      """        let index = if remap.is_empty() { i } else { remap[i] };
        let p = deltas[iset].as_ref().unwrap().actions[index].last_strategy;
        let wr = if node.to_move_white""")
    segment = segment.replace("strategy[i]", "p")
    segment = replace(segment, "    for (i, &k) in keys.iter().enumerate() {",
                      "    for i in 0..keys.len() {")
    segment = replace(segment, "        let stats = delta.actions.get_mut(&k).unwrap();",
                      """        let index = if remap.is_empty() { i } else { remap[i] };
        let stats = &mut delta.actions[index];""")
    source = source[:start] + segment + source[end:]
    return replace(source, "                for (key, change) in delta.actions {",
                   """                let keys = &self.nodes[delta.first_node as usize].child_keys;
                for (&key, change) in keys.iter().zip(delta.actions) {""")
