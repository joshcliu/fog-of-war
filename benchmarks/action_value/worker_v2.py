"""Qualified capacity endpoints with the unchanged private continuation policy."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.stateful_actions import worker as stateful
from benchmarks.action_value.capacity_client import Actor
from benchmarks.action_value.worker import main
if __name__=='__main__':
    stateful.Actor=Actor
    main()
