"""Start Fogitos v12-rc17 under the arena protocol."""
import argparse
import json
import os
from pathlib import Path
import runpy
import secrets
import sys

ROOT = Path(__file__).resolve().parent
# Defaults for this release. Any of them can be overridden from the environment.
DEFAULTS = {
    "FOW_EXPAND_PAUSE": "3",      # expansion workers get priority on the tree lock
    "FOW_EVAL_COMMAND": "evalmoves",  # one engine pass values every legal move
    "FOW_MAX_NODES": "9000000",       # memory guard: remembered histories plus tree nodes
    "FOW_MAX_RSS_MIB": "2600",        # memory guard: worker resident memory
    "FOW_BELIEF_THREADS": "3",
    "FOW_SEARCH_CAP": "8",
    "FOW_CLOCK_RESERVE": "30",
    "FOW_CLOCK_SHARE": "20",
    "FOW_EXPAND_PAUSE_CAP": "0.25",
    "FOW_BUDGET_FROM_START": "1",
    "FOW_BELIEF_RATE": "14000",
    "FOW_ROOTS_ON_CAP": "256",
    "FOW_ROOTS_OFF_CAP": "256",
    "FOW_PRIOR_LIKE": "0.3",
    "FOW_PRIOR_REACH": "0.15",
    "FOW_LIKE_MEMORY": "1",
    "FOW_POLICY_FILE": "model/policy.bin",
    "FOW_BOOK_FILE": "model/book.bin",
    "FOW_BELIEF_KEEP": "100000",
    "FOW_WEIGHT_HYBRID": "1",
    "FOW_WEIGHT_ROOTS": "128",
    "FOW_WEIGHT_TOP": "0",
    "FOW_PRIOR_WEIGHT": "0.35",
    "FOW_KING_CHECK": "1",
    "FOW_BELIEF_REPAIR": "1",
    "FOW_ENGINE_TOP": "2000",
    "FOW_ENGINE_TERMS": "2.816,-7.948,0.032,0.358",
    "FOW_CASTLE_NO_PV": "1",
    "FOW_OPENING_LINES": "1",
    "FOW_KING_OPENING": "12",
    "FOW_KING_TRAP": "0.05",
    "FOW_KING_OPENING_COUNT": "3",
    "FOW_KING_OPENING_GAP": "0.001",
    "FOW_LINE_VETO": "0.03",
    "FOW_LINE_GUARD": "1",
    "FOW_NO_REPEAT": "2",
    "FOW_LINE_WHITE": "none",
    "FOW_LEAF_SILENT": "0.25",
    "FOW_SLIP": "1",
    "FOW_FOG_VALUE": "1",
    "FOW_FOG_FORM": "2",
    "FOW_POSTERIOR_ROOTS": "cold",
    "FOW_ROOTS_EVEN": "0.5",
    "FOW_GADGET_KL": "0.15",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--metrics", help="Optional per-turn JSONL output for local analysis")
    args = parser.parse_args()
    seed = secrets.randbits(63) if args.seed is None else args.seed
    if not 0 <= seed < 2**63:
        parser.error("Expected a nonnegative signed 64-bit seed")
    thp = runpy.run_path(str(ROOT / "thp_policy.py"))["configure"](allow_unsupported=True)
    for key, value in DEFAULTS.items():
        os.environ.setdefault(key, value)
    os.environ.update(
        FOW_TACTICAL32="tactical",
        FOW_STREAMED_SEARCH="0",
        FOW_PRIOR_PYTHON=sys.executable,
        FOW_PRIOR_SCRIPT=str(ROOT / "benchmarks/v6_tactical_sampler/server.py"),
        FOW_PRIOR_MODEL=str(ROOT / "model"),
        OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1",
    )
    settings = {key: os.environ[key] for key in DEFAULTS}
    print(json.dumps(dict(checkpoint="fogitos-v12-rc17", seed=seed, thp=thp, settings=settings)),
          file=sys.stderr, flush=True)
    command = [sys.executable, "-I", "-S", "-B", "-u", str(ROOT / "player.py"),
               "--role", "candidate", "--brain", str(ROOT / "bin/brain"),
               "--engine", str(ROOT / "bin/stockfish14"), "--seed", str(seed), "--rounds", "0"]
    if args.metrics:
        command.extend(["--metrics", args.metrics])
    os.execv(sys.executable, command)


if __name__ == "__main__":
    main()
