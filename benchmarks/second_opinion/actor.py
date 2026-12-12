"""Capture both private value estimates on the same completed belief ledger."""
import importlib.util
import json
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from selection import decide


def run(payload, private):
    source = HERE.parent / "compiled_reach/second_look_synced.py"
    spec = importlib.util.spec_from_file_location("frozen_two_searches", source)
    frozen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(frozen)
    sys.path[:0] = [str(payload / "correctness/native"), str(payload / "correctness/source/src"),
                    str(payload / "runtime/site-packages"), str(payload)]
    from benchmarks.misty_catastrophe_shortcircuit import policy
    guards = []
    class Recorder(policy.Controller):
        def play(self, *args, **kwargs):
            move, row = super().play(*args, **kwargs)
            guards.append(row["kingGuard"])
            return move, row
    with patch.object(policy, "Controller", Recorder):
        result = frozen.run(payload, private)
    if result.get("usable"):
        result["decision"] = decide(result["first"]["move"], result["second"]["move"], guards)
    return result


if __name__ == "__main__":
    payload, private, destination = map(Path, sys.argv[1:])
    with destination.open("x") as handle:
        json.dump(run(payload, json.loads(private.read_text())), handle, allow_nan=False)
