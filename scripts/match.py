"""Run paired local games against the MIT capture-preferring baseline."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "vendor" / "mit-starter"))
from referee import run_match


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", type=int, default=1)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--base-time", type=float, default=180)
    parser.add_argument("--increment", type=float, default=2)
    parser.add_argument("--max-plies", type=int, default=1000)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.pairs < 1:
        parser.error("--pairs must be positive")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    output = args.output or ROOT / "results" / stamp
    output.mkdir(parents=True, exist_ok=False)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                            capture_output=True, text=True).stdout.strip() or None
    dirty = bool(subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                               capture_output=True, text=True).stdout.strip())
    records = []
    for pair in range(args.pairs):
        seed = args.seed + pair
        ours = ["bash", str(ROOT / "run.sh"), "--seed", str(seed)]
        other = [sys.executable, "-u", str(ROOT / "vendor/mit-starter/baseline.py"),
                 "--seed", str(seed)]
        for color in ("white", "black"):
            white, black = (ours, other) if color == "white" else (other, ours)
            replay = run_match(white, black, base=args.base_time,
                               increment=args.increment, max_plies=args.max_plies,
                               white_name="Fogitos" if color == "white" else "MIT baseline",
                               black_name="Fogitos" if color == "black" else "MIT baseline")
            filename = f"seed-{seed}-{color}.json"
            (output / filename).write_text(json.dumps(replay, indent=2) + "\n")
            record = {"seed": seed, "color": color, "result": replay["result"],
                      "reason": replay["reason"], "plies": len(replay["frames"]) - 1,
                      "protocolFailure": replay.get("failedSide"), "replay": filename}
            records.append(record)
            print(f"Fogitos {color}: {record['result']}, {record['reason']}, {record['plies']} plies")
    summary = {"commit": commit, "workingTreeDirty": dirty, "python": sys.version,
               "timeControl": {"base": args.base_time, "increment": args.increment},
               "maxPlies": args.max_plies, "games": records}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"Saved {output}")
    if any(r["protocolFailure"] or r["result"] == "*" for r in records):
        raise SystemExit("Match failed a protocol or runtime check; inspect the replay.")


if __name__ == "__main__":
    main()
