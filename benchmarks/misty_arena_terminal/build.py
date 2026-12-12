"""Isolated royal-terminal semantics on the EP-repaired released source."""
from pathlib import Path
from datetime import datetime, timezone
import os
import shutil
import zipfile

from benchmarks.misty_counterfactual_repair.build import replace_once, unpack

ROOT = Path(__file__).resolve().parents[2]


def prepare(plan):
    base = ROOT / plan['build']
    base.mkdir(parents=True, exist_ok=False)
    parent = base / 'parent'
    with zipfile.ZipFile(ROOT / plan['parentArchive']) as archive:
        for name in archive.namelist():
            if name.startswith('sources/misty/fow_rust/'):
                dest = parent / 'source/fow_rust' / name.removeprefix('sources/misty/fow_rust/')
            elif name.startswith('correctness/source/src/'):
                dest = parent / 'source/src' / name.removeprefix('correctness/source/src/')
            elif name.startswith('correctness/native/'):
                dest = parent / 'native' / name.removeprefix('correctness/native/')
            else:
                continue
            assert dest.resolve().is_relative_to(parent.resolve())
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(archive.read(name))
            # Preserve the verified archive's metadata. Otherwise extraction
            # order can make immutable source appear newer than its extension.
            timestamp = datetime(*archive.getinfo(name).date_time, tzinfo=timezone.utc).timestamp()
            os.utime(dest, (timestamp, timestamp))
    candidate = base / 'candidate'
    shutil.copytree(parent / 'source', candidate / 'source')
    path = candidate / 'source/fow_rust/src/lib.rs'
    text = path.read_text()
    text = replace_once(text, '    private_castling: bool,',
                        '    private_castling: bool,\n    arena_terminal: bool,')
    text = replace_once(text, '            private_castling: false,',
                        '            private_castling: false,\n            arena_terminal: false,')
    text = replace_once(text, '    /// Set before constructing a tree. Do not change an existing partition.',
        '    /// Arena royal semantics are immutable for the lifetime of a tree.\n'
        '    fn set_arena_terminal(&mut self, enabled: bool) -> PyResult<()> {\n'
        '        if !self.nodes.is_empty() {\n'
        '            return Err(pyo3::exceptions::PyValueError::new_err("arena terminal requires an empty tree"));\n'
        '        }\n'
        '        self.arena_terminal = enabled;\n'
        '        Ok(())\n'
        '    }\n\n'
        '    /// Set before constructing a tree. Do not change an existing partition.')
    text = replace_once(text, '/// Global move-identity key — mirrors gt_cfr._mk:',
        '// The arena ends a turn when the PREVIOUS mover has left its king\n'
        '// capturable. A threatened side-to-move still gets its escape turn.\n'
        '// Missing-current-king handling retains the legacy defensive contract;\n'
        '// such states are unreachable in an arena game ending before capture.\n'
        'fn arena_royal_value(setup: &Setup) -> Option<f64> {\n'
        '    let previous = setup.turn.other();\n'
        '    let king = setup.board.king_of(previous);\n'
        '    if king.is_none() || is_square_attacked(&setup.board, king.unwrap(),\n'
        '            setup.turn, setup.board.occupied()) {\n'
        '        return Some(if setup.turn == Color::White { 1.0 } else { -1.0 });\n'
        '    }\n'
        '    if setup.board.king_of(setup.turn).is_none() {\n'
        '        return Some(if setup.turn == Color::White { -1.0 } else { 1.0 });\n'
        '    }\n'
        '    None\n'
        '}\n\n'
        '/// Global move-identity key — mirrors gt_cfr._mk:')
    # Leave all other game variants and the disabled path byte-equivalent.
    text = replace_once(text, '        let (to_move_white, is_terminal, pos) = match self.game {',
        '        let mut arena_root_value = None;\n'
        '        let (to_move_white, is_terminal, pos) = match self.game {')
    text = replace_once(text,
        '                let term = setup.board.king_of(Color::White).is_none()\n'
        '                    || setup.board.king_of(Color::Black).is_none();',
        '                arena_root_value = if self.arena_terminal { arena_royal_value(&setup) } else { None };\n'
        '                let term = if self.arena_terminal { arena_root_value.is_some() } else {\n'
        '                    setup.board.king_of(Color::White).is_none()\n'
        '                        || setup.board.king_of(Color::Black).is_none()\n'
        '                };')
    text = replace_once(text, '            terminal_val_white: 0.0,\n            infoset,\n            child_keys:',
        '            terminal_val_white: arena_root_value.unwrap_or(0.0),\n            infoset,\n            child_keys:')
    text = replace_once(text, '        let parent_pos = match parent.pos.clone() {',
        '        if self.arena_terminal && parent.is_terminal { return Ok(Vec::new()); }\n'
        '        let parent_pos = match parent.pos.clone() {')
    text = replace_once(text,
        '            let is_terminal = white_king_gone || black_king_gone;\n'
        '            let (leaf_value, terminal_val_white) = if is_terminal {',
        '            let arena_value = if self.arena_terminal { arena_royal_value(&next_setup) } else { None };\n'
        '            let is_terminal = if self.arena_terminal { arena_value.is_some() } else { white_king_gone || black_king_gone };\n'
        '            let (leaf_value, terminal_val_white) = if let Some(value) = arena_value {\n'
        '                (if perspective_white { value } else { -value }, value)\n'
        '            } else if is_terminal {')
    path.write_text(text)
    path = candidate / 'source/src/fow_chess/cfr/gt_cfr.py'
    text = replace_once(path.read_text(), '    eng = _bounded.wrap_eq(eng)\n',
        '    eng = _bounded.wrap_eq(eng)\n'
        '    if os.environ.get("FOW_EQ_ARENA_TERMINAL") == "1":\n'
        '        if carryover_infosets or carryover_subtree:\n'
        '            raise ValueError("arena-terminal study requires fresh trees")\n'
        '        eng.set_arena_terminal(True)\n')
    path.write_text(text)
    path = candidate / 'source/src/fow_chess/rules.py'
    text = path.read_text()
    marker = '    def is_terminal(self, board: Any) -> bool:\n'
    text = replace_once(text, marker, marker +
        '        import os\n'
        '        if os.environ.get("FOW_EQ_ARENA_TERMINAL") == "1":\n'
        '            king = board.king(not board.turn)\n'
        '            return king is None or board.is_attacked_by(board.turn, king) or board.king(board.turn) is None\n')
    marker = '    def terminal_value(self, board: Any, perspective: Any) -> float:\n'
    text = replace_once(text, marker, marker +
        '        import os\n'
        '        if os.environ.get("FOW_EQ_ARENA_TERMINAL") == "1":\n'
        '            king = board.king(not board.turn)\n'
        '            if king is None or board.is_attacked_by(board.turn, king):\n'
        '                return 1.0 if board.turn == perspective else -1.0\n')
    path.write_text(text)
    changed = [str(p.relative_to(candidate/'source')) for p in (candidate/'source').rglob('*')
               if p.is_file() and p.read_bytes() != (parent/'source'/p.relative_to(candidate/'source')).read_bytes()]
    assert sorted(changed) == ['fow_rust/src/lib.rs', 'src/fow_chess/cfr/gt_cfr.py', 'src/fow_chess/rules.py']
    return changed
