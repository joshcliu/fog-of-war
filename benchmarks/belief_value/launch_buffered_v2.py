"""Instrumentation around the actual frozen launch; no playing-code edits."""
import argparse
import importlib.util
from pathlib import Path
import runpy
import sys


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--payload', type=Path, required=True)
    p.add_argument('--seed', type=int, required=True)
    p.add_argument('--metrics', type=Path, required=True)
    p.add_argument('--private-log', type=Path)
    p.add_argument('--json-interface', action='store_true')
    a = p.parse_args()
    here = Path(__file__).resolve().parent
    root = a.payload.resolve()
    # Load research-only wrappers by absolute path before the frozen launcher
    # changes cwd/import roots. Never import mutable bot source from this repo.
    telemetry = load('_belief_telemetry', here/'telemetry_buffered.py')
    actor = load('_private_actor', here.parent/'continuation_value/actor_v3.py') if a.json_interface else None
    metrics = a.metrics.resolve()
    private_log = a.private_log.resolve() if a.private_log else None
    sys.path[:0] = [str(root), str(root/'correctness/source/src'), str(root/'runtime/site-packages')]
    sys.dont_write_bytecode = True
    from benchmarks.misty_deadline_contract import adapter
    wire_main = adapter.main

    def main_after_frozen_configuration():
        if private_log is not None:
            telemetry.install(adapter, private_log, a.seed)
        if actor is not None:
            return actor.serve(adapter)
        return wire_main()

    shutdown = load('_belief_shutdown', here/'graceful_shutdown.py')
    shutdown.install()
    adapter.main = main_after_frozen_configuration
    sys.argv = [str(root/'launch.py'), '--seed', str(a.seed), '--metrics', str(metrics)]
    runpy.run_path(str(root/'launch.py'), run_name='__main__')


if __name__ == '__main__':
    main()
