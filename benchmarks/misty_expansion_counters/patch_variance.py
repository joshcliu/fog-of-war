"""Count-plus-uncertainty ablation on an isolated copy of the frozen crate.

Q remains the original solver mean. At each completed expansion, update moments
of the pre-expansion Q estimates for every action at each visited information
set. Extra solver passes alone cannot manufacture confidence. This is not a
claim to reproduce the paper's current conditional action values exactly.
"""
from benchmarks.misty_expansion_counters.patch import patch as count_patch, replace_once


def patch(text):
    text = count_patch(text)
    text = replace_once(text, '''struct ExpansionCounts {
    visits: u64,
    actions: FxHashMap<u32, u64>,
}''', '''struct ExpansionCounts {
    visits: u64,
    actions: FxHashMap<u32, u64>,
    moments: FxHashMap<u32, (u64, f64, f64)>,
}''')
    text = replace_once(text,
        '    pending_expansion: Option<(u32, Vec<(u32, u32)>)>,',
        '    pending_expansion: Option<(u32, Vec<(u32, u32, Vec<(u32, f64)>)>)>,')
    start = text.index('fn eq_expansion_puct(')
    end = text.index('/// CPython `random.Random.', start)
    body = text[start:end]
    body = replace_once(body, '    let sigma = eq_empirical_variance(iset, key).sqrt();', '''    let (n, sum, sum_sq) = counts.and_then(|x| x.moments.get(&key))
        .copied().unwrap_or((0, 0.0, 0.0));
    let total = (n + 2) as f64;
    let mean = sum / total;
    let sigma = ((sum_sq + 2.0 * PRIOR_VARIANCE) / total - mean * mean)
        .max(0.0).sqrt();''')
    text = text[:start] + body + text[end:]
    text = replace_once(text,
        '                expansion_path.push((infoset, kept_keys[kept_choice]));', '''                // Freeze estimates at selection time, before expansion mutates values.
                let estimates = keys.iter().map(|&k|
                    (k, eq_q_value(&self.infosets[infoset as usize], k))
                ).collect();
                expansion_path.push((infoset, kept_keys[kept_choice], estimates));''')
    text = replace_once(text, '''            for (infoset, key) in path {
                let counts = self.expansion_counts.entry(infoset).or_default();
                counts.visits += 1;
                *counts.actions.entry(key).or_default() += 1;
            }''', '''            for (infoset, key, estimates) in path {
                let counts = self.expansion_counts.entry(infoset).or_default();
                counts.visits += 1;
                *counts.actions.entry(key).or_default() += 1;
                for (action, value) in estimates {
                    let moment = counts.moments.entry(action).or_default();
                    moment.0 += 1;
                    moment.1 += value;
                    moment.2 += value * value;
                }
            }''')
    anchor = '    /// Transplant gt_cfr\'s selection RNG'
    text = replace_once(text, anchor, '''    /// Independent diagnostic access to committed expansion-value samples.
    fn expansion_moments_get(&self, infoset: u32, keys: Vec<u32>) -> Vec<(u64, f64, f64)> {
        let counts = self.expansion_counts.get(&infoset);
        keys.iter().map(|k| counts.and_then(|x| x.moments.get(k))
            .copied().unwrap_or((0, 0.0, 0.0))).collect()
    }

''' + anchor)
    return text
