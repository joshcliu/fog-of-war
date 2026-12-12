"""Isolated, default-off count ablation; does not alter solver Q/variance.

Apply only to a copied frozen crate. Candidate integration and builds require a
separately registered protocol. The live/frozen modules are never edited here.
"""


def replace_once(text, old, new):
    assert text.count(old) == 1, old[:120]
    return text.replace(old, new, 1)


def patch(text):
    text = replace_once(text, '#[pyclass]\npub struct EqEngine {', '''
// Expansion counts are separate from solver visits used for values/regrets.
#[derive(Default)]
struct ExpansionCounts {
    visits: u64,
    actions: FxHashMap<u32, u64>,
}

#[pyclass]
pub struct EqEngine {''')
    text = replace_once(text, '    infosets: Vec<EqInfoset>,\n    rng: Mt19937,', '''    infosets: Vec<EqInfoset>,
    expansion_counting: bool,
    expansion_counts: FxHashMap<u32, ExpansionCounts>,
    pending_expansion: Option<(u32, Vec<(u32, u32)>)>,
    rng: Mt19937,''')
    text = replace_once(text, '            infosets: Vec::new(),\n            rng:', '''            infosets: Vec::new(),
            expansion_counting: false,
            expansion_counts: FxHashMap::default(),
            pending_expansion: None,
            rng:''')
    for name in ('reset_tree', 'reset_tree_keep_infosets', 'reset_for_carryover'):
        anchor = f'    fn {name}(&mut self, words: Vec<u32>, index: usize) {{'
        text = replace_once(text, anchor, anchor + '''
        self.expansion_counts.clear();
        self.pending_expansion = None;''')

    # Keep historical Q and sigma exactly fixed; only N(I), N(I,a) differ.
    anchor = '/// CPython `random.Random._randbelow_with_getrandbits(n)`:'
    text = replace_once(text, anchor, '''fn eq_expansion_puct(
    iset: &EqInfoset, key: u32, c: f64, counts: Option<&ExpansionCounts>,
) -> f64 {
    let q = eq_q_value(iset, key);
    let sigma = eq_empirical_variance(iset, key).sqrt();
    let n_infoset = counts.map(|x| x.visits).unwrap_or(0).max(1);
    let n_action = counts.and_then(|x| x.actions.get(&key)).copied().unwrap_or(0);
    q + c * sigma * (n_infoset as f64).sqrt() / (1.0 + n_action as f64)
}

''' + anchor)
    anchor = '    fn select_leaf(&mut self, root_id: u32, exploring_white: bool) -> Option<u32> {\n        let mut node_id = root_id;'
    text = replace_once(text, anchor, '''    fn select_leaf(&mut self, root_id: u32, exploring_white: bool) -> Option<u32> {
        // A new selection abandons an uncommitted previous selection.
        self.pending_expansion = None;
        let mut expansion_path = Vec::new();
        let mut node_id = root_id;''')
    # Scope replacements to this method; other walks retain their semantics.
    start = text.index('    fn select_leaf(')
    end = text.index('    /// Compute the k-KLUSS keep-set', start)
    body = text[start:end]
    body = replace_once(body, '                return Some(node_id);', '''                if self.expansion_counting {
                    self.pending_expansion = Some((node_id, expansion_path));
                }
                return Some(node_id);''')
    body = replace_once(body, '                        let s = eq_puct(iset, k, PUCT_C);', '''                        let s = if self.expansion_counting {
                            eq_expansion_puct(iset, k, PUCT_C,
                                self.expansion_counts.get(&infoset))
                        } else {
                            eq_puct(iset, k, PUCT_C)
                        };''')
    body = replace_once(body, '            node_id = children[kept_indices[kept_choice]];', '''            if self.expansion_counting {
                expansion_path.push((infoset, kept_keys[kept_choice]));
            }
            node_id = children[kept_indices[kept_choice]];''')
    text = text[:start] + body + text[end:]

    # Commit once after all newly expanded children have their evaluated values.
    start = text.index('    fn seed_expansion(')
    end = text.index('    /// A node\'s current leaf value', start)
    body = text[start:end]
    body = replace_once(body, '        Ok(())\n    }', '''        if self.expansion_counting
            && self.pending_expansion.as_ref().map(|p| p.0) == Some(parent_id)
        {
            let (_, path) = self.pending_expansion.take().unwrap();
            for (infoset, key) in path {
                let counts = self.expansion_counts.entry(infoset).or_default();
                counts.visits += 1;
                *counts.actions.entry(key).or_default() += 1;
            }
        }
        Ok(())
    }''')
    text = text[:start] + body + text[end:]
    text = replace_once(text, '            Some(iset) => eq_puct(iset, key, c),', '''            Some(iset) if self.expansion_counting =>
                eq_expansion_puct(iset, key, c, self.expansion_counts.get(&infoset)),
            Some(iset) => eq_puct(iset, key, c),''')
    anchor = '    /// Transplant gt_cfr\'s selection RNG'
    text = replace_once(text, anchor, '''    /// Experimental per-search expansion-count ablation. Default is false.
    fn set_expansion_counting(&mut self, on: bool) {
        if self.expansion_counting != on {
            self.expansion_counts.clear();
            self.pending_expansion = None;
        }
        self.expansion_counting = on;
    }

    /// Diagnostics only; original solver counters remain independently exposed.
    fn expansion_counts_get(&self, infoset: u32, keys: Vec<u32>) -> (u64, Vec<u64>) {
        let counts = self.expansion_counts.get(&infoset);
        (counts.map(|x| x.visits).unwrap_or(0), keys.iter().map(|k|
            counts.and_then(|x| x.actions.get(k)).copied().unwrap_or(0)
        ).collect())
    }

''' + anchor)
    return text
