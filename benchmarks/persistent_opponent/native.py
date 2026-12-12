"""Add a root chance draw between a strategic and a fitted opponent to frozen native CFR."""
from benchmarks.opponent_slip.native import replace


def changed(source, odds):
    if len(odds)!=4096 or not all(0 < x <= 1 for x in odds):
        raise ValueError("Expected a finite positive prior for each pair of squares")
    table = ", ".join(format(x,".17e") for x in odds)
    constants = """
static ROOT_TYPE_ENABLED: AtomicBool = AtomicBool::new(false);
static ROOT_TYPE_PASSES: AtomicUsize = AtomicUsize::new(0);
const ROOT_TYPE_ODDS: [f64; 4096] = [TABLE_BODY];

fn modeled_strategy(keys: &[u32], white: bool) -> Vec<f64> {
    let flip: usize = if white { 0 } else { 56 };
    let mut values: Vec<f64> = keys.iter().map(|&k| {
        let from = (k as usize & 63) ^ flip;
        let to = ((k as usize >> 6) & 63) ^ flip;
        ROOT_TYPE_ODDS[from + 64 * to]
    }).collect();
    let sum: f64 = values.iter().sum();
    let floor = 0.05 / keys.len() as f64;
    for v in values.iter_mut() { *v = 0.95 * *v / sum + floor; }
    values
}
""".replace("TABLE_BODY",table)
    start = source.index("fn eq_traverse_reach(")
    end = source.index("/// Read-only value of a node",start)
    typed = source[start:end].replace("eq_traverse_reach(", "eq_traverse_root_type(")
    typed = replace(typed,"    black_reach: f64,", "    black_reach: f64,\n    fixed: bool,")
    typed = replace(typed,"    let mut child_values", """    let prescribed = fixed && node.to_move_white != perspective_white;
    let strategy = if prescribed { modeled_strategy(keys, node.to_move_white) } else { strategy };
    let mut child_values""")
    typed = replace(typed,"perspective_white, wr, br)?", "perspective_white, wr, br, fixed)?")
    typed = replace(typed,"    delta.visits += 1;", "    if !fixed { delta.visits += 1; }")
    typed = replace(typed,"stats.regret += counterfactual_reach * sign * (child_values[i] - value);",
                    "if !prescribed { stats.regret += 0.5 * counterfactual_reach * sign * (child_values[i] - value); }")
    typed = replace(typed,"        stats.visit_count += 1;", "        if !fixed { stats.visit_count += 1; }")
    typed = replace(typed,"stats.value_sum += av;", "stats.value_sum += 0.5 * av;")
    typed = replace(typed,"stats.value_sq_sum += av * av;", "stats.value_sq_sum += 0.5 * av * av;")
    source = source[:end]+constants+typed+source[end:]
    start = source.index("fn eq_eval(")
    end = source.index("#[pymethods]",start)
    readout = source[start:end].strip()
    assert readout.endswith("}")
    model = readout.replace("eq_eval(", "eq_eval_fixed_type(")
    model = replace(model,"let strategy = eq_current_strategy(&infosets[node.infoset as usize], &node.child_keys);",
                    """let strategy = if node.to_move_white == perspective_white {
        eq_current_strategy(&infosets[node.infoset as usize], &node.child_keys)
    } else { modeled_strategy(&node.child_keys, node.to_move_white) };""")
    source = source[:end]+model+"\n\n"+source[end:]
    for name in ("c","r"):
        old = f"eq_eval(&self.nodes, &self.infosets, {name}, perspective_white)"
        conditional = old.replace("eq_eval(","eq_eval_fixed_type(")
        source = replace(source,old,"{ let free = "+old+"; if ROOT_TYPE_ENABLED.load(Ordering::Relaxed) { 0.5 * free + 0.5 * "+conditional+" } else { free } }")
    start = source.index("    fn equilibrium_pass_reach_weighted(")
    end = source.index("    // --- solution / snapshot",start)
    body = source[start:end]
    old = """            eq_traverse_reach(&self.nodes, &self.infosets, &mut deltas,
                root, perspective_white, wr, br)
                .map_err(pyo3::exceptions::PyValueError::new_err)?;"""
    body = replace(body,"        for (&root, &w)", """        let enabled = ROOT_TYPE_ENABLED.load(Ordering::Relaxed);
        for (&root, &w)""")
    body = replace(body,old,"""            if enabled {
                for fixed in [false, true] {
                    eq_traverse_root_type(&self.nodes, &self.infosets, &mut deltas,
                        root, perspective_white, wr, br, fixed)
                        .map_err(pyo3::exceptions::PyValueError::new_err)?;
                }
            } else {
"""+old+"\n            }")
    body = replace(body,"        Ok(())","""        if enabled { ROOT_TYPE_PASSES.fetch_add(1, Ordering::Relaxed); }
        Ok(())""")
    methods = """
    #[staticmethod]
    fn enable_root_opponent_type() { ROOT_TYPE_ENABLED.store(true, Ordering::Relaxed); }

    #[staticmethod]
    fn root_opponent_type_passes() -> usize { ROOT_TYPE_PASSES.load(Ordering::Relaxed) }

"""
    return source[:start]+body+methods+source[end:]
