"""Add opt-in per-node exploration priorities to the pinned native search."""
from benchmarks.opponent_slip.native import replace


def changed(source):
    source = replace(source, "    kluss_parent_of: FxHashMap<u32, u32>,",
                     "    private_priors: FxHashMap<u32, Vec<f64>>,\n    private_draws: u64,\n    kluss_parent_of: FxHashMap<u32, u32>,")
    source = replace(source, "            kluss_parent_of: FxHashMap::default(),",
                     "            private_priors: FxHashMap::default(),\n            private_draws: 0,\n            kluss_parent_of: FxHashMap::default(),")
    reset = "        self.kluss_parent_of.clear();"
    if source.count(reset) != 3:
        raise ValueError("Unexpected native reset paths")
    source = source.replace(reset,"        self.private_priors.clear();\n        self.private_draws = 0;\n" + reset)
    anchor = "    fn node_infoset(&self, node_id: u32) -> Option<u32> {"
    methods = """    fn private_priority_draws(&self) -> u64 { self.private_draws }

    fn set_private_prior(&mut self, id: u32, weights: Vec<f64>) -> PyResult<()> {
        let count = self.nodes.get(id as usize).map(|n| n.child_keys.len());
        if count != Some(weights.len()) || weights.is_empty()
                || weights.iter().any(|p| !p.is_finite() || *p <= 0.) {
            return Err(pyo3::exceptions::PyValueError::new_err("invalid private exploration prior"));
        }
        self.private_priors.insert(id, weights);
        Ok(())
    }

"""
    source = replace(source, anchor, methods + anchor)
    anchor = "                    support[mt_randbelow(&mut self.sel_rng, support.len())]"
    at = source.index("    fn select_leaf(")
    end = source.index("    fn set_kluss_keep_from(", at)
    body = replace(source[at:end], anchor, """                    if let Some(all) = self.private_priors.get(&node_id) {
                        let sum: f64 = kept_indices.iter().map(|&i| all[i]).sum();
                        let weights: Vec<f64> = kept_indices.iter().map(|&i|
                            0.75 * all[i] / sum + 0.25 / kept_indices.len() as f64).collect();
                        self.private_draws += 1;
                        eq_sample(&weights, &mut self.sel_rng)
                    } else {
                        support[mt_randbelow(&mut self.sel_rng, support.len())]
                    }""")
    return source[:at] + body + source[end:]
