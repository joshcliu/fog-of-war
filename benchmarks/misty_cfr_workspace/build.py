"""Prepare an isolated allocation-reduction experiment; no controller change."""
from pathlib import Path
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[2]


def once(text, old, new):
    assert text.count(old) == 1, old[:100]
    return text.replace(old, new)


def prepare(plan):
    source = ROOT / plan['source']; target = ROOT / plan['build']
    target.mkdir(exist_ok=False)
    for sub in ('fow_rust', 'src'):
        shutil.copytree(source / sub, target / 'source' / sub,
                        ignore=shutil.ignore_patterns('target', '__pycache__', '*.egg-info'))
    path = target / 'source/fow_rust/src/lib.rs'; text = path.read_text()
    function = text[text.index('fn eq_traverse_reach('):text.index('/// Read-only value of a node under the CURRENT strategy')]
    assert function.rstrip().endswith('}')
    candidate = function.replace('eq_traverse_reach(', 'eq_traverse_reach_workspace(')
    candidate = once(candidate, '    deltas: &mut [Option<EqReachDelta>],\n',
        '    deltas: &mut [Option<EqReachDelta>],\n    child_workspace: &mut [f64],\n')
    candidate = once(candidate,
        '    let strategy: Vec<f64> = keys.iter().map(|k| entry.actions[k].last_strategy).collect();\n'
        '    let mut child_values = Vec::with_capacity(keys.len());\n', '')
    candidate = once(candidate, '    for (i, &child) in node.child_nodes.iter().enumerate() {\n',
        '    for (i, &child) in node.child_nodes.iter().enumerate() {\n'
        '        let probability = deltas[iset].as_ref().unwrap().actions[&keys[i]].last_strategy;\n')
    candidate = candidate.replace('strategy[i]', 'probability')
    candidate = once(candidate, 'nodes, infosets, deltas, child, perspective_white, wr, br',
        'nodes, infosets, deltas, child_workspace, child, perspective_white, wr, br')
    candidate = once(candidate, '        child_values.push(cv);',
        '        child_workspace[child as usize] = cv;')
    candidate = candidate.replace('child_values[i]', 'child_workspace[node.child_nodes[i] as usize]')
    method = (ROOT / 'benchmarks/misty_counterfactual_repair/method.rs.inc').read_text()
    assert method in text
    new_method = method.replace('fn equilibrium_pass_reach_weighted(', 'fn equilibrium_pass_reach_workspace_weighted(')
    new_method = once(new_method, '        for (&root, &w) in root_ids.iter().zip(weights.iter()) {',
        '        let mut child_workspace = vec![0.0f64; self.nodes.len()];\n'
        '        for (&root, &w) in root_ids.iter().zip(weights.iter()) {')
    new_method = once(new_method,
        'eq_traverse_reach(&self.nodes, &self.infosets, &mut deltas,',
        'eq_traverse_reach_workspace(&self.nodes, &self.infosets, &mut deltas, &mut child_workspace,')
    text = once(text, function, function + '\n' + candidate)
    text = once(text, method, method + '\n' + new_method)
    path.write_text(text)
    changed = [str(p.relative_to(target/'source')) for p in (target/'source').rglob('*')
               if p.is_file() and p.read_bytes() != (source/p.relative_to(target/'source')).read_bytes()]
    assert changed == ['fow_rust/src/lib.rs']
    return dict(changed=changed,defaultChanged=False,controllerIntegrated=False,
        note='All histories and unweighted expansion statistics retained. This is allocation reduction, not partial pruning.')


def unpack(target):
    wheels=list((target/'wheels').glob('*.whl'));assert len(wheels)==1
    destination=target/'native';destination.mkdir()
    with zipfile.ZipFile(wheels[0]) as wheel:
        for name in wheel.namelist():assert (destination/name).resolve().is_relative_to(destination.resolve())
        wheel.extractall(destination)
