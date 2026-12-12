"""Keep the original process-group stop checks and capture the cause of a transient inspection failure."""
import os
import signal
import subprocess
import time

from benchmarks.misty_rules_baselines.turn_isolation import GroupControl


class CheckedGroup(GroupControl):
    def freeze(self):
        for attempt in range(2):
            try:
                super().freeze()
                return
            except Exception as exc:
                retryable=isinstance(exc, subprocess.TimeoutExpired) or (
                    type(exc) is RuntimeError and str(exc)=='Bot group did not stop')
                self.events.append(dict(operation='freeze-inspection-error',side=self.side,
                    exception=type(exc).__name__,message=str(exc),at=time.monotonic(),
                    retrying=bool(attempt==0 and retryable and self.frozen)))
                if attempt or not retryable or not self.frozen:
                    raise
                # The opponent is still frozen. The second verification takes
                # place before the referee accepts a move or changes players.
                if self.proc.poll() is not None:raise
                os.killpg(self.proc.pid,signal.SIGSTOP)


def isolated_bot(parent, events):
    class Isolated(parent):
        def _control(self, operation):
            if self.control is None:
                self.control=CheckedGroup(self.proc,'white' if self.side else 'black',events)
            return super()._control(operation)
    return Isolated

