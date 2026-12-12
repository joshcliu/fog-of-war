"""Launch the November 18 overflow-sampling Obscuro checkpoint."""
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
    arguments = parser.parse_args()
    seed = arguments.seed if arguments.seed is not None else secrets.randbits(63)
    if not 0 <= seed < 2**63:
        parser.error("Seed must fit a nonnegative signed 64-bit integer")

    policy = runpy.run_path(str(ROOT / "thp_policy.py"))
    thp = policy["configure"](allow_unsupported=True)
    print(json.dumps({"checkpoint": "obscuro-overflow", "seed": seed, "thp": thp}),
          file=sys.stderr, flush=True)
    bot = str(ROOT / "bin" / "obscuro")
    os.execv(bot, [bot, "--mode", "reference", "--paper-v2",
                   "--engine", str(ROOT / "bin" / "stockfish14"),
                   "--worlds", "256", "--capacity", "4000000", "--seconds", "1",
                   "--seed", str(seed), "--overflow-sample", "262144", "--diagnostics"])

if __name__ == "__main__":
    main()
