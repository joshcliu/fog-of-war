"""Isolated native initialization repair; frozen parents are never edited."""
from pathlib import Path
import shutil

from benchmarks.misty_counterfactual_repair.build import replace_once, unpack
from benchmarks.misty_castling_key.build import prepare as prepare_combined

ROOT = Path(__file__).resolve().parents[2]


def prepare(plan):
    if plan['combined']:
        prepare_combined(plan)
    else:
        source, build = ROOT/plan['source'], ROOT/plan['build']
        build.mkdir(parents=True, exist_ok=False)
        for sub in ('fow_rust', 'src'):
            shutil.copytree(source/sub, build/'source'/sub,
                ignore=shutil.ignore_patterns('target', '__pycache__', '*.egg-info'))
    copied = ROOT/plan['build']/'source'
    native = copied/'fow_rust/src/lib.rs'
    text = native.read_text()
    text = replace_once(text, 'struct EqInfoset {\n    visits:',
        'struct EqInfoset {\n    expansion_seeded: bool,\n    visits:')
    text = replace_once(text, '    infosets: Vec<EqInfoset>,\n',
        '    infosets: Vec<EqInfoset>,\n    seed_once: bool,\n')
    text = replace_once(text, '            infosets: Vec::new(),\n',
        '            infosets: Vec::new(),\n            seed_once: false,\n')
    text = replace_once(text,
        '    /// Select the game this engine solves. Chess (default) keeps byte-identical',
        '    /// Opt-in first-information-set initialization. Configure only a fresh tree.\n'
        '    fn set_seed_once(&mut self, enabled: bool) -> PyResult<()> {\n'
        '        if !self.nodes.is_empty() || !self.infosets.is_empty() {\n'
        '            return Err(pyo3::exceptions::PyValueError::new_err("seed-once requires a fresh tree"));\n'
        '        }\n'
        '        self.seed_once = enabled;\n'
        '        Ok(())\n'
        '    }\n\n'
        '    /// Select the game this engine solves. Chess (default) keeps byte-identical')
    text = replace_once(text,
        '        let iset = &mut self.infosets[infoset as usize];\n'
        '        for (i, &k) in keys.iter().enumerate() {\n'
        '            iset.actions.entry(k).or_default().regret = if i == best_i { 1.0 } else { 0.0 };',
        '        let iset = &mut self.infosets[infoset as usize];\n'
        '        // Every expansion above receives its own leaf evaluations. Only\n'
        '        // the first history initializes the shared regret minimizer\n'
        '        // (Obscuro, section 3.8.6). Explicitly seeded/learned state is\n'
        '        // also preserved, including across reset_tree_keep_infosets.\n'
        '        if self.seed_once && (iset.expansion_seeded || !iset.actions.is_empty()) {\n'
        '            return Ok(());\n'
        '        }\n'
        '        iset.expansion_seeded = true;\n'
        '        for (i, &k) in keys.iter().enumerate() {\n'
        '            iset.actions.entry(k).or_default().regret = if i == best_i { 1.0 } else { 0.0 };')
    native.write_text(text)
    solver = copied/'src/fow_chess/cfr/gt_cfr.py'
    text = replace_once(solver.read_text(), '    eng = _bounded.wrap_eq(eng)\n',
        '    eng = _bounded.wrap_eq(eng)\n'
        '    if os.environ.get("FOW_EQ_SEED_ONCE") == "1":\n'
        '        if carryover_infosets or carryover_subtree:\n'
        '            raise ValueError("seed-once controller study uses fresh trees")\n'
        '        eng.set_seed_once(True)\n')
    solver.write_text(text)
    changed = [str(p.relative_to(copied)) for p in copied.rglob('*') if p.is_file()
        and p.read_bytes() != (ROOT/plan['source']/p.relative_to(copied)).read_bytes()]
    assert sorted(changed) == ['fow_rust/src/lib.rs', 'src/fow_chess/cfr/gt_cfr.py']
    return changed
