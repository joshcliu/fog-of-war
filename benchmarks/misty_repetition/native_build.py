"""Isolated, default-off draw terminal primitive and expansion hook."""
from pathlib import Path
import shutil
from benchmarks.misty_counterfactual_repair.build import replace_once, unpack

ROOT = Path(__file__).resolve().parents[2]


def prepare(plan):
    source = ROOT / plan['build'] / 'source'
    source.parent.mkdir(parents=True, exist_ok=False)
    shutil.copytree(ROOT / plan['source'], source,
        ignore=shutil.ignore_patterns('target', '__pycache__', '*.egg-info'))
    path = source / 'fow_rust/src/lib.rs'
    text = path.read_text()
    text = replace_once(text, 'struct EqNode {\n', 'struct EqNode {\n'
        '    certified_draw: bool,\n    values_seeded: bool,\n')
    anchor = 'self.nodes.push(EqNode {\n'
    assert text.count(anchor) == 5
    text = text.replace(anchor, anchor +
        '                certified_draw: false,\n                values_seeded: false,\n')
    text = replace_once(text,
        '        let parent_pos = match parent.pos.clone() {\n',
        '        // Certified history terminals cannot be reopened by structural expansion.\n'
        '        if parent.certified_draw { return Ok(Vec::new()); }\n'
        '        let parent_pos = match parent.pos.clone() {\n')
    text = replace_once(text,
        '        let values: Vec<f64> = values.iter().zip(children.iter()).map(|(&v, &cid)| {\n',
        '        self.nodes[parent_id as usize].values_seeded = true;\n'
        '        let values: Vec<f64> = values.iter().zip(children.iter()).map(|(&v, &cid)| {\n')
    text = replace_once(text,
        '            if n.cost_perspective.is_some() { v - n.information_cost } else { v }\n',
        '            if n.certified_draw { 0.0 }\n'
        '            else if n.cost_perspective.is_some() { v - n.information_cost } else { v }\n')
    text = replace_once(text,
        '                    || child.cost_perspective.is_some() || !child.child_nodes.is_empty()\n',
        '                    || child.certified_draw\n'
        '                    || child.cost_perspective.is_some() || !child.child_nodes.is_empty()\n')
    text = replace_once(text,
        '    // --- solution / snapshot accessors (read-side, for parity + extraction) ---',
        (ROOT/'benchmarks/misty_repetition/native_method.rs.inc').read_text() + '\n'
        '    // --- solution / snapshot accessors (read-side, for parity + extraction) ---')
    path.write_text(text)
    path = source/'src/fow_chess/cfr/gt_cfr.py'; text = path.read_text()
    text = replace_once(text, 'def _rust_expand_and_seed(\n',
        '# Explicit scoped experimental injection; absent in every default controller.\n'
        '_CERTIFIED_DRAW_HOOK = None\n\n\ndef _rust_expand_and_seed(\n')
    text = replace_once(text,
        '    children = eng.expand_node(node_id, persp_white)\n'
        '    if not children:\n        return 0\n',
        '    children = eng.expand_node(node_id, persp_white)\n'
        '    if not children:\n        return 0\n'
        '    if _CERTIFIED_DRAW_HOOK is not None:\n'
        '        children = _CERTIFIED_DRAW_HOOK(eng, node_id, children)\n')
    path.write_text(text)
    return ['fow_rust/src/lib.rs', 'src/fow_chess/cfr/gt_cfr.py']

