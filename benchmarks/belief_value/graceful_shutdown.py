"""Let the frozen controller's finally block run on referee-owned SIGTERM."""
import signal


def install():
    def terminate(signum, frame):
        # A second termination retains ordinary force-stop semantics. The
        # referee's existing SIGKILL deadline also remains unchanged.
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, terminate)
