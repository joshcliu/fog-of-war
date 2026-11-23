"""Start Fogitos Tactical 32 under the arena protocol."""
import argparse
import json
import os
from pathlib import Path
import runpy
import secrets
import sys

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--metrics", help="Optional per-turn JSONL output for local analysis")
    args = parser.parse_args()
    seed = secrets.randbits(63) if args.seed is None else args.seed
    if not 0 <= seed < 2**63:
        parser.error("Expected a nonnegative signed 64-bit seed")
    thp = runpy.run_path(str(ROOT / "thp_policy.py"))["configure"](allow_unsupported=True)
    os.environ.update(
        FOW_TACTICAL32="tactical",
        FOW_STREAMED_SEARCH="0",
        FOW_PRIOR_PYTHON=sys.executable,
        FOW_PRIOR_SCRIPT=str(ROOT / "benchmarks/v6_tactical_sampler/server.py"),
        FOW_PRIOR_MODEL=str(ROOT / "model"),
        OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1",
    )
    print(json.dumps(dict(checkpoint="fogitos-tactical32",seed=seed,thp=thp)),
          file=sys.stderr, flush=True)
    command = [sys.executable, "-I", "-S", "-B", "-u", str(ROOT / "player.py"),
               "--role", "candidate", "--brain", str(ROOT / "bin/brain"),
               "--engine", str(ROOT / "bin/stockfish14"), "--seed", str(seed), "--rounds", "0"]
    if args.metrics:
        command.extend(["--metrics", args.metrics])
    os.execv(sys.executable, command)


if __name__ == "__main__":
    main()
