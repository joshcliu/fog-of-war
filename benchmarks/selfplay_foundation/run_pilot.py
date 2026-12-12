"""One locked job: training contracts, two fixed seeds, then all held-out checks."""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))

from benchmarks.selfplay_foundation.train_pilot import main as train
from benchmarks.selfplay_foundation.evaluate_pilot import main as evaluate


if __name__=='__main__':
    # An exception in training exits this process; evaluation cannot run on a
    # failed/partial pilot. The outer worker owns compute/source/GPU locks.
    train()
    evaluate()
