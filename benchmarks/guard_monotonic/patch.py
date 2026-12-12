"""Opt-in correction: material redirects cannot increase same-sample king risk."""
import ast
import hashlib
import inspect
from pathlib import Path
import textwrap


def make_guard(module, *, enabled=False):
    from benchmarks.misty_catastrophe_shortcircuit.patch import make_shortcircuit, ENGINE_SHA256
    if not enabled:
        return make_shortcircuit(module)
    assert hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest() == ENGINE_SHA256
    original = module.EngineV2._catastrophe_prune
    tree = ast.parse(textwrap.dedent(inspect.getsource(original.__wrapped__)))
    tree.body[0].decorator_list = []
    code = ast.unparse(tree)
    floor = "self._hv_prune_king_floor if self._hv_prune_king_floor is not None else float(os.environ.get('FOW_HV_PRUNE_KING_FLOOR', '0'))"
    for field, threshold in ((2, 'tau_eff'), (1, 'frac')):
        anchor = f'mat_safe = [m for m in action_values if hv_risk(m)[{field}] < {threshold}]'
        assert code.count(anchor) == 1
        replacement = (f'if hv_risk(move)[{field}] < {threshold} and hv_risk(move)[0] <= ({floor}):\n'
                       '                return move\n'
                       '            king_limit = hv_risk(move)[0]\n'
                       f'            mat_safe = [m for m in action_values if hv_risk(m)[{field}] < {threshold}'
                       ' and hv_risk(m)[0] <= king_limit]')
        code = code.replace(anchor, replacement)
    namespace = dict(vars(module))
    exec(compile(code, '<isolated-monotonic-material-prune>', 'exec'), namespace)
    return module._bounded.bounded_guard(namespace['_catastrophe_prune'])
