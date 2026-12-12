"""Avoid alternatives when the existing catastrophe policy retains its input."""
import ast
import hashlib
import inspect
from pathlib import Path
import textwrap

ENGINE_SHA256='d1fc263384ea996d0290ae8ec610562439c0a6eb817a812bf60bdbe3d75068b7'


def make_shortcircuit(module):
    assert hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()==ENGINE_SHA256
    original=module.EngineV2._catastrophe_prune
    tree=ast.parse(textwrap.dedent(inspect.getsource(original.__wrapped__)))
    tree.body[0].decorator_list=[]
    code=ast.unparse(tree)
    floor="self._hv_prune_king_floor if self._hv_prune_king_floor is not None else float(os.environ.get('FOW_HV_PRUNE_KING_FLOOR', '0'))"
    for line,field,threshold in [
            ('mat_safe = [m for m in action_values if hv_risk(m)[2] < tau_eff]',2,'tau_eff'),
            ('mat_safe = [m for m in action_values if hv_risk(m)[1] < frac]',1,'frac')]:
        assert code.count(line)==1,line
        replacement=(f'if hv_risk(move)[{field}] < {threshold} and hv_risk(move)[0] <= ({floor}):\n'
                     '            return move\n        '+line)
        # Both anchors sit under the adaptive/nonadaptive branch at 12 spaces.
        replacement=replacement.replace('\n            return','\n                return').replace('\n        mat_safe','\n            mat_safe')
        code=code.replace(line,replacement)
    namespace=dict(vars(module))
    exec(compile(code,'<isolated-catastrophe-shortcircuit>','exec'),namespace)
    return module._bounded.bounded_guard(namespace['_catastrophe_prune'])
