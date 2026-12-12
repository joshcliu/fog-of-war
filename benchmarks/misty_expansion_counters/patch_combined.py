"""Port the isolated expansion-statistics ablation to the frozen repair release.

The seed-once fast return still completes an expansion: evaluated children are
installed before that return. Both successful paths must commit the pending
selection exactly once. Invalid/empty evaluations must not commit it.
"""
from benchmarks.misty_expansion_counters.patch import replace_once
from benchmarks.misty_expansion_counters.patch_variance import patch as statistics_patch


def patch(text):
    # Normalize adjacent field anchors for reuse of the frozen, tested patch.
    # Moving these named fields does not change their initialization or policy.
    text = replace_once(text, '    infosets: Vec<EqInfoset>,\n    seed_once: bool,',
        '    seed_once: bool,\n    infosets: Vec<EqInfoset>,')
    text = replace_once(text, '            infosets: Vec::new(),\n            seed_once: false,',
        '            seed_once: false,\n            infosets: Vec::new(),')
    text = statistics_patch(text)
    start = text.index('        if self.expansion_counting\n', text.index('    fn seed_expansion('))
    end = text.index('        Ok(())', start)
    commit = text[start:end]
    text = text[:start] + '        eq_commit_expansion_statistics(self, parent_id);\n' + text[end:]
    text = replace_once(text,
        '        if self.seed_once && (iset.expansion_seeded || !iset.actions.is_empty()) {\n            return Ok(());',
        '        if self.seed_once && (iset.expansion_seeded || !iset.actions.is_empty()) {\n'
        '            eq_commit_expansion_statistics(self, parent_id);\n            return Ok(());')
    anchor = 'fn eq_expansion_puct('
    helper = ('fn eq_commit_expansion_statistics(engine: &mut EqEngine, parent_id: u32) {\n'
        + commit.replace('self.', 'engine.') + '}\n\n')
    text = replace_once(text, anchor, helper + anchor)
    anchor = '    /// Independent diagnostic access to committed expansion-value samples.'
    text = replace_once(text, anchor, '''    /// Read-only diagnostics: infosets, committed path steps, action visits,
    /// value samples, and whether a selected frontier is still pending.
    fn expansion_statistics_summary(&self) -> (usize, u64, u64, u64, bool) {
        (self.expansion_counts.len(),
         self.expansion_counts.values().map(|x| x.visits).sum(),
         self.expansion_counts.values().map(|x| x.actions.values().sum::<u64>()).sum(),
         self.expansion_counts.values().map(|x| x.moments.values().map(|m| m.0).sum::<u64>()).sum(),
         self.pending_expansion.is_some())
    }

''' + anchor)
    return text


def python_hook(text):
    anchor = '    eng = _bounded.wrap_eq(eng)\n'
    return replace_once(text, anchor, anchor + '''    if os.environ.get("FOW_EQ_EXPANSION_STATS") == "1":
        if carryover_infosets or carryover_subtree:
            raise ValueError("expansion-statistics study requires fresh trees")
        eng.set_expansion_counting(True)
''')
