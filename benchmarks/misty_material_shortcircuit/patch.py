"""An isolated material-guard callable with a policy-preserving safe-move exit."""
import ast
import hashlib
import inspect
from pathlib import Path
import textwrap

ENGINE_SHA256 = 'd1fc263384ea996d0290ae8ec610562439c0a6eb817a812bf60bdbe3d75068b7'


def make_shortcircuit(module):
    assert hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest() == ENGINE_SHA256
    original = module.EngineV2._commit_material_check
    tree = ast.parse(textwrap.dedent(inspect.getsource(original.__wrapped__)))
    tree.body[0].decorator_list = []
    code = ast.unparse(tree)
    anchor = 'best_v = max(action_values.values())'
    assert code.count(anchor) == 1
    # A zero-risk move cannot be improved by the unchanged minimum-king-risk
    # comparison. If material-safe and kfrac>0, it also passes the hard veto.
    # Reuse the existing deterministic sample and risk function/cache.
    code = code.replace(anchor,
        'initial_king_risk, initial_material_unsafe = _risk(move)\n'
        '        if initial_king_risk == 0.0 and not initial_material_unsafe and kfrac > 0.0:\n'
        '            return move\n        '+anchor)
    namespace = dict(vars(module))
    exec(compile(code, '<isolated-material-shortcircuit>', 'exec'), namespace)
    return module._bounded.bounded_guard(namespace['_commit_material_check'])
