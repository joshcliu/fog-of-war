"""Compose the reach correction with private own-castling information only."""
from pathlib import Path
from benchmarks.misty_counterfactual_repair.build import prepare as reach_prepare, replace_once, unpack

ROOT=Path(__file__).resolve().parents[2]


def prepare(plan):
    changed=reach_prepare(plan)
    source=ROOT/plan['build']/'source'
    native=source/'fow_rust/src/lib.rs';text=native.read_text()
    text=replace_once(text,'    game: GameKind,\n    infosets:',
        '    game: GameKind,\n    private_castling: bool,\n    infosets:')
    text=replace_once(text,'            game: GameKind::Chess,\n            infosets:',
        '            game: GameKind::Chess,\n            private_castling: false,\n            infosets:')
    text=replace_once(text,'    /// Select the game this engine solves. Chess (default) keeps byte-identical',
        '    /// Set before constructing a tree. Do not change an existing partition.\n'
        '    fn set_private_castling(&mut self, enabled: bool) -> PyResult<()> {\n'
        '        if !self.nodes.is_empty() {\n'
        '            return Err(pyo3::exceptions::PyValueError::new_err("private castling requires an empty tree"));\n'
        '        }\n'
        '        self.private_castling = enabled;\n'
        '        Ok(())\n'
        '    }\n\n'
        '    /// Select the game this engine solves. Chess (default) keeps byte-identical')
    text=replace_once(text,'/// Global move-identity key — mirrors gt_cfr._mk:',
        '// Rights of our own king/rooks are known to that player. Never read\n'
        '// opponent rights, hidden pieces or position evaluations into its key.\n'
        'fn private_castling_hist(hist: u64, setup: &Setup, white: bool) -> u64 {\n'
        '    let home_rank = if white { 0xffu64 } else { 0xff00000000000000u64 };\n'
        '    roll_hist(hist, setup.castling_rights.0 & home_rank)\n'
        '}\n\n'
        '/// Global move-identity key — mirrors gt_cfr._mk:')
    text=replace_once(text,'        let infoset = self.intern_infoset(to_move_white, 0);',
        '        let (hist_white, hist_black) = if self.private_castling {\n'
        '            match &pos {\n'
        '                NodePos::Chess(p) => {\n'
        '                    let setup = unpack(p);\n'
        '                    (private_castling_hist(0, &setup, true), private_castling_hist(0, &setup, false))\n'
        '                }\n'
        '                #[allow(unreachable_patterns)]\n'
        '                _ => return Err(pyo3::exceptions::PyValueError::new_err("private castling is chess-only")),\n'
        '            }\n'
        '        } else { (0, 0) };\n'
        '        let infoset = self.intern_infoset(to_move_white, if to_move_white { hist_white } else { hist_black });')
    text=replace_once(text,'            pos: Some(pos),\n            hist_white: 0,\n            hist_black: 0,',
        '            pos: Some(pos),\n            hist_white,\n            hist_black,')
    text=replace_once(text,'            let child_hist_white = roll_hist(parent_hist_white, hash_obs_key(&wkey));\n'
        '            let child_hist_black = roll_hist(parent_hist_black, hash_obs_key(&bkey));',
        '            let mut child_hist_white = roll_hist(parent_hist_white, hash_obs_key(&wkey));\n'
        '            let mut child_hist_black = roll_hist(parent_hist_black, hash_obs_key(&bkey));\n'
        '            if self.private_castling {\n'
        '                child_hist_white = private_castling_hist(child_hist_white, &next_setup, true);\n'
        '                child_hist_black = private_castling_hist(child_hist_black, &next_setup, false);\n'
        '            }')
    native.write_text(text)
    py=source/'src/fow_chess/cfr/gt_cfr.py';text=py.read_text()
    text=replace_once(text,'    eng = _bounded.wrap_eq(eng)\n',
        '    eng = _bounded.wrap_eq(eng)\n'
        '    if os.environ.get("FOW_EQ_CF_REACH") == "1":\n'
        '        if carryover_infosets or carryover_subtree:\n'
        '            raise ValueError("private castling experiment does not support carryover")\n'
        '        eng.set_private_castling(True)\n')
    py.write_text(text)
    return changed
