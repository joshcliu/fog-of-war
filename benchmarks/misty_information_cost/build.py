"""Isolated persistent root-cost primitive on the combined correctness core.

No controller uses it yet. All existing entry points retain zero-cost behavior.
"""
from pathlib import Path
from benchmarks.misty_seed_once.build import prepare as prepare_corrected
from benchmarks.misty_counterfactual_repair.build import replace_once, unpack

ROOT = Path(__file__).resolve().parents[2]


def prepare(plan):
    prepare_corrected(dict(plan, combined=True))
    path = ROOT / plan['build'] / 'source/fow_rust/src/lib.rs'
    text = path.read_text()
    text = replace_once(text, 'struct EqNode {\n',
        'struct EqNode {\n'
        '    information_cost: f64,\n'
        '    cost_perspective: Option<bool>,\n'
        '    root_costs_set: bool,\n')
    # Five constructors: Python mirror, chess root, chess/xiangqi/mini children.
    anchor = 'self.nodes.push(EqNode {\n'
    assert text.count(anchor) == 5
    text = text.replace(anchor, anchor +
        '                information_cost: 0.0,\n'
        '                cost_perspective: None,\n'
        '                root_costs_set: false,\n')
    start = text.index('    fn expand_node(\n')
    end = text.index('    fn ', start + 12)
    chess = replace_once(text[start:end],
        '        let parent_to_move_white = parent.to_move_white;\n',
        '        let inherited_cost = parent.information_cost;\n'
        '        let cost_perspective = parent.cost_perspective;\n'
        '        if cost_perspective.is_some() && cost_perspective != Some(perspective_white) {\n'
        '            return Err(pyo3::exceptions::PyValueError::new_err("cost perspective changed"));\n'
        '        }\n'
        '        let parent_to_move_white = parent.to_move_white;\n')
    text = text[:start] + chess + text[end:]
    # Only chess expansion inherits the paid root-action cost. Its returned
    # tuple remains RAW: seed_expansion accepts raw evaluator/terminal values.
    old = ('                information_cost: 0.0,\n'
           '                cost_perspective: None,\n'
           '                root_costs_set: false,\n'
           '                to_move_white: child_to_move_white,\n'
           '                is_terminal,\n'
           '                leaf_value,\n'
           '                terminal_val_white,\n'
           '                infoset,\n'
           '                child_keys: Vec::new(),\n'
           '                child_nodes: Vec::new(),\n'
           '                pos: Some(NodePos::Chess(pack(&next_setup))),')
    new = ('                information_cost: inherited_cost,\n'
           '                cost_perspective,\n'
           '                root_costs_set: false,\n'
           '                to_move_white: child_to_move_white,\n'
           '                is_terminal,\n'
           '                leaf_value: if cost_perspective.is_some() { leaf_value - inherited_cost } else { leaf_value },\n'
           '                terminal_val_white: if is_terminal && cost_perspective.is_some() {\n'
           '                    terminal_val_white - if perspective_white { inherited_cost } else { -inherited_cost }\n'
           '                } else { terminal_val_white },\n'
           '                infoset,\n'
           '                child_keys: Vec::new(),\n'
           '                child_nodes: Vec::new(),\n'
           '                pos: Some(NodePos::Chess(pack(&next_setup))),')
    text = replace_once(text, old, new)
    text = replace_once(text,
        '        for (i, &cid) in children.iter().enumerate() {\n'
        '            self.nodes[cid as usize].leaf_value = values[i];\n'
        '        }\n',
        '        // Raw evaluator scores enter once. An inherited paid cost is\n'
        '        // retained at every frontier, including terminal descendants.\n'
        '        if children.iter().any(|cid| {\n'
        '            let n = &self.nodes[*cid as usize];\n'
        '            n.cost_perspective.is_some() && n.cost_perspective != Some(perspective_white)\n'
        '        }) {\n'
        '            return Err(pyo3::exceptions::PyValueError::new_err("cost perspective changed"));\n'
        '        }\n'
        '        let values: Vec<f64> = values.iter().zip(children.iter()).map(|(&v, &cid)| {\n'
        '            let n = &self.nodes[cid as usize];\n'
        '            if n.cost_perspective.is_some() { v - n.information_cost } else { v }\n'
        '        }).collect();\n'
        '        for (i, &cid) in children.iter().enumerate() {\n'
        '            self.nodes[cid as usize].leaf_value = values[i];\n'
        '        }\n')
    text = replace_once(text,
        '    // --- solution / snapshot accessors (read-side, for parity + extraction) ---',
        (ROOT/'benchmarks/misty_information_cost/method.rs.inc').read_text() + '\n'
        '    // --- solution / snapshot accessors (read-side, for parity + extraction) ---')
    path.write_text(text)
    return ['fow_rust/src/lib.rs', 'src/fow_chess/cfr/gt_cfr.py']
