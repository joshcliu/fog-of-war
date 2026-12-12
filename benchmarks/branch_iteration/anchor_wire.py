"""Record the same learned bot's full stderr before the referee truncates its copy."""
from pathlib import Path
import sys

from research.selfplay.bot import main


class CopyLog:
    def __init__(self, original, log):
        self.original = original
        self.log = log

    def write(self, message):
        self.log.write(message)
        return self.original.write(message)

    def flush(self):
        self.log.flush()
        self.original.flush()


if __name__ == "__main__":
    output = Path(sys.argv.pop(1))
    with output.open("x") as log:
        original = sys.stderr
        try:
            sys.stderr = CopyLog(original, log)
            main()
        finally:
            sys.stderr = original
