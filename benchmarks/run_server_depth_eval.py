"""Reuse the audited depth runner with a separately locked Linux study plan."""
import argparse
import json
from pathlib import Path
import run_depth_eval as runner

if __name__ == '__main__':
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--plan', type=Path, required=True)
    args, _ = parser.parse_known_args()
    plan = json.loads(args.plan.read_text())
    runner.OUTPUT = runner.ROOT / plan['outputRoot']
    runner.main()
