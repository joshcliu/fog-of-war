"""Select the frozen parent using the seat assigned by the arena."""
import os
from pathlib import Path
import runpy
import sys


def main():
    # The parent execs a new Python process. A buffered reader here could
    # consume part of a pipelined observation and lose it at that exec.
    wire = sys.stdin.buffer.raw
    if wire.readline(128).strip() != b"fow":
        raise ValueError("missing arena protocol header")
    time_control = wire.readline(128).decode("ascii").strip()
    seat, _, _ = time_control.split()
    launcher = {"w": "launch_white.py", "b": "launch_black.py"}[seat]
    os.environ["FOGITOS_PROTOCOL_START"] = time_control
    runpy.run_path(str(Path(__file__).with_name(launcher)), run_name="__main__")


if __name__ == "__main__":
    main()
