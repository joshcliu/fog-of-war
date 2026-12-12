"""Expose the frozen all-game Resolve controller through the existing private RPC."""
import importlib.util
from pathlib import Path
import runpy
import sys


def main():
    # All following arguments are exactly the historical adapter's arguments.
    entry = Path(sys.argv[1]).resolve()
    assert entry.parts[-3:] == ("benchmarks", "misty_resolve_throughout", "adapter.py")
    frozen_root = entry.parents[2]
    sys.path.insert(0, str(frozen_root))
    from benchmarks.misty_deadline_contract import adapter
    assert Path(adapter.__file__).resolve().is_relative_to(frozen_root)
    rpc = Path(__file__).resolve().parents[1] / "continuation_value/actor_v3.py"
    spec = importlib.util.spec_from_file_location("private_rpc", rpc)
    protocol = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(protocol)
    adapter.main = lambda: protocol.serve(adapter)
    sys.argv = [str(entry), *sys.argv[2:]]
    runpy.run_path(str(entry), run_name="__main__")


if __name__ == "__main__":
    main()
