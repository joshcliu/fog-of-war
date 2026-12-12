"""Fresh Python overlay; reuse the immutable tested native cost primitive."""
from pathlib import Path
import shutil
import ast
from benchmarks.misty_counterfactual_repair.build import replace_once

ROOT=Path(__file__).resolve().parents[2]


def prepare(plan):
    source=ROOT/plan['source'];target=ROOT/plan['build']/'source'
    target.mkdir(parents=True,exist_ok=False)
    shutil.copytree(source/'src',target/'src',ignore=shutil.ignore_patterns('__pycache__','*.egg-info'))
    path=target/'src/fow_chess/cfr/gt_cfr.py';text=path.read_text()
    text=replace_once(text,
        '    eng, node_id: int, stockfish_eval, perspective, rules, persp_white: bool\n',
        '    eng, node_id: int, stockfish_eval, perspective, rules, persp_white: bool, *, cached_children=None\n')
    text=replace_once(text,'    children = eng.expand_node(node_id, persp_white)\n',
        '    children = eng.expand_node(node_id, persp_white) if cached_children is None else cached_children\n')
    start=text.index('def solve_multiroot_rust_tree(')
    head,tail=text[:start],text[start:]
    tail=replace_once(tail,'    rules: Rules = _DEFAULT_RULES,\n',
        '    rules: Rules = _DEFAULT_RULES,\n    information_cost_state=None,\n')
    tail=replace_once(tail,'    expansions_done = 0\n    root_sizes: list[int] = []\n',
        '    from benchmarks.misty_information_cost.objective import price_roots\n'
        '    _priced_children = price_roots(eng, root_ids, root_boards, persp_white, information_cost_state)\n'
        '    expansions_done = 0\n    root_sizes: list[int] = []\n')
    tail=replace_once(tail,
        '            sz += _rust_expand_and_seed(eng, rid, stockfish_eval, perspective, rules, persp_white)\n',
        '            sz += _rust_expand_and_seed(eng, rid, stockfish_eval, perspective, rules, persp_white,\n'
        '                cached_children=None if _priced_children is None else _priced_children[rid])\n')
    path.write_text(head+tail)
    path=target/'src/fow_chess/engine_v2.py';text=path.read_text()
    text=replace_once(text,'            solution = solve_multiroot_rust_tree(\n                [r.truth for r in roots],\n',
        '            from benchmarks.misty_information_cost.objective import context as _information_context\n'
        '            self.last_information_cost = _information_context(self)\n'
        '            solution = solve_multiroot_rust_tree(\n'
        '                [r.truth for r in roots],\n'
        '                information_cost_state=self.last_information_cost,\n')
    text=replace_once(text,'            self.gadget_blueprint.set_prev_value(solution.value_at_root)\n',
        '            from benchmarks.misty_information_cost.objective import physical_previous_value\n'
        '            self.gadget_blueprint.set_prev_value(physical_previous_value(\n'
        '                solution, getattr(self, "last_information_cost", None)))\n')
    path.write_text(text)
    changed=[str(f.relative_to(target)) for f in (target/'src').rglob('*') if f.is_file()
             and f.read_bytes()!=(source/f.relative_to(target)).read_bytes()]
    assert sorted(changed)==['src/fow_chess/cfr/gt_cfr.py','src/fow_chess/engine_v2.py']
    for name in changed:ast.parse((target/name).read_text(),filename=str(target/name))
    return changed
