"""Recompute each legal move, private view, clock debit and terminal outcome from the full archive."""
import runpy
from pathlib import Path

if __name__ == "__main__":
    verifier = Path(__file__).resolve().parents[1] / "rc22_leverage_forks/replay_verify.py"
    runpy.run_path(str(verifier), run_name="__main__")
