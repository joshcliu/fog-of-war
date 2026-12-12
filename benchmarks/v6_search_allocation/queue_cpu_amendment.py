"""Run a waiting v6 dispatcher with its registered concurrency-only amendment."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from benchmarks.v6_misty_transfers import queue_survival
from benchmarks.v6_search_allocation import dispatch_signal


def validate(original, amended):
    parent = json.loads(original.read_text())
    execution = json.loads(amended.read_text())
    note = execution.pop("resourceAmendment")
    if note["parent"] != str(original.relative_to(ROOT)) or note["parentSha256"] != hashlib.sha256(original.read_bytes()).hexdigest():
        raise ValueError("Original registration differs from the amendment")
    old = parent["resources"]["maximumWorkers"]
    new = execution["resources"]["maximumWorkers"]
    if (old, new) != (note["originalMaximumWorkers"], note["amendedMaximumWorkers"]) or not old < new <= 64:
        raise ValueError("Invalid worker-count amendment")
    execution["resources"]["maximumWorkers"] = old
    if execution != parent:
        raise ValueError("Changes outside worker concurrency")
    return hashlib.sha256(amended.read_bytes()).hexdigest()


if __name__ == "__main__":
    watchers = {
        dispatch_signal.STUDY: (dispatch_signal, dispatch_signal.dispatch, dispatch_signal.record),
        queue_survival.JOB: (queue_survival, queue_survival.worker, queue_survival.save),
    }
    module, dispatch, record = watchers[sys.argv[1]]
    original = module.PLAN
    amended = original.with_name(original.stem + "-cpu-amendment.json")
    pin = validate(original, amended)
    if pin != sys.argv[2]:
        raise ValueError("Execution manifest hash mismatch")
    module.PLAN = amended
    try:
        dispatch(pin)
    except BaseException as exc:
        record("dispatch stopped", error=repr(exc), protocolSha256=pin)
        raise
