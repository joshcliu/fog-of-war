"""Delay SEE during king-only ranking; retain the frozen completion policy.

Constructs a separate callable. It never patches EngineV2, the installed source,
or an adapter. Callers must explicitly choose the returned experimental method.
"""
import ast
import hashlib
import inspect
from pathlib import Path
import textwrap

ENGINE_SHA256 = 'd1fc263384ea996d0290ae8ec610562439c0a6eb817a812bf60bdbe3d75068b7'


def make_lazy(engine_module):
    source = Path(engine_module.__file__)
    if hashlib.sha256(source.read_bytes()).hexdigest() != ENGINE_SHA256:
        raise ValueError('Material guard requires the exact frozen engine')
    original = engine_module.EngineV2._commit_material_check
    tree = ast.parse(textwrap.dedent(inspect.getsource(original.__wrapped__)))
    assert len(tree.body) == 1 and isinstance(tree.body[0], ast.FunctionDef)
    tree.body[0].decorator_list = []
    code = ast.unparse(tree)
    changes = {
        '_risk_cache: dict[str, tuple[float, bool]] = {}':
            '_risk_cache: dict[tuple[str, bool], tuple[float, bool]] = {}',
        'def _risk(m):': 'def _risk(m, material=True):',
        'key = m.uci()': 'key = (m.uci(), material)',
        'elif not king_only and': 'elif material and not king_only and',
        'kr = {m: _risk(m)[0] for m in cand}':
            'kr = {m: _risk(m, material=False)[0] for m in cand}',
    }
    for before, after in changes.items():
        if code.count(before) != 1:
            raise ValueError('Frozen guard patch anchor changed: ' + before)
        code = code.replace(before, after)
    namespace = dict(vars(engine_module))
    exec(compile(code, '<isolated-lazy-material-guard>', 'exec'), namespace)
    return engine_module._bounded.bounded_guard(namespace['_commit_material_check'])
