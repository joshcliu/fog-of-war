"""Instance-local guard replacement; no default or frozen source mutation."""
import ast
import hashlib
import inspect
from pathlib import Path
import textwrap
from types import MethodType

from benchmarks.misty_native_exchange.binding import Exchange

ENGINE_SHA256 = 'd1fc263384ea996d0290ae8ec610562439c0a6eb817a812bf60bdbe3d75068b7'
GUARDS = ('_commit_material_check', '_catastrophe_prune')


def make_guard(module, name, exchange):
    assert name in GUARDS
    assert hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest() == ENGINE_SHA256
    original = getattr(module.EngineV2, name)
    tree = ast.parse(textwrap.dedent(inspect.getsource(original.__wrapped__)))
    tree.body[0].decorator_list = []

    class ReplaceImport(ast.NodeTransformer):
        count = 0

        def visit_ImportFrom(self, node):
            if node.level == 1 and node.module == 'cfr.gt_cfr':
                replacements = [a for a in node.names if a.name == '_max_opponent_material_gain']
                if replacements:
                    assert len(replacements) == 1 and replacements[0].asname == '_mmg'
                    self.count += 1
                    node.names = [a for a in node.names if a not in replacements]
                    assert node.names
                    assign = ast.parse('_mmg = _native_exchange').body[0]
                    return [node, ast.copy_location(assign, node)]
            return node

    replacement = ReplaceImport()
    tree = replacement.visit(tree)
    assert replacement.count == 1
    ast.fix_missing_locations(tree)
    namespace = dict(vars(module), _native_exchange=exchange)
    exec(compile(tree, '<instance-native-exchange-'+name+'>', 'exec'), namespace)
    return module._bounded.bounded_guard(namespace[name])


def install(engine, module, library, *, enabled=False):
    if not enabled:
        return None
    assert all(name not in vars(engine) for name in GUARDS), 'Guard already overridden'
    exchange = Exchange(library, module._bounded)
    # Construct both methods before changing either instance attribute.
    replacements = {name:MethodType(make_guard(module, name, exchange), engine) for name in GUARDS}
    for name, method in replacements.items():
        setattr(engine, name, method)
    return exchange
