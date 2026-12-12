"""Load the isolated extension beside, never instead of, the frozen native one."""
import importlib.util
import sys
import types


def load(path):
    name='dfs_replay_native.fow_rust'
    if name in sys.modules:return sys.modules[name]
    parent=types.ModuleType('dfs_replay_native');parent.__path__=[]
    sys.modules[parent.__name__]=parent
    spec=importlib.util.spec_from_file_location(name,str(path))
    module=importlib.util.module_from_spec(spec)
    sys.modules[name]=module;spec.loader.exec_module(module)
    return module
