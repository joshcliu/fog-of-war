"""Preserve a native-bot forfeit when Darwin refuses a signal to a closed clone."""
from contextlib import ExitStack
import json
from pathlib import Path
import select
import socket
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_live_forks.controller import ChildWorker
from benchmarks.v6_search_allocation import extra_time_forks

original_close = ChildWorker.close


def close(self):
    try:
        original_close(self)
    except PermissionError:
        # An open peer must still report the original cleanup error. This handles
        # the narrow case when a bot has already exited and closed its protocol.
        if sys.platform != "darwin" or not select.select([self.sock],[],[],0)[0]:
            raise
        if self.sock.recv(1,socket.MSG_PEEK) != b"":
            raise
        self.proc.stdin.close()
        self.proc.stdout.close()
        self.sock.close()


def qualify():
    for state in ("open", "hasData", "closed"):
        with ExitStack() as stack:
            sock, peer = socket.socketpair()
            stack.callback(sock.close)
            stack.callback(peer.close)
            worker = ChildWorker(sock,0)
            stack.callback(worker.proc.stdin.close)
            stack.callback(worker.proc.stdout.close)
            if state == "closed":
                peer.close()
            elif state == "hasData":
                peer.sendall(b"x")
            # No signal is sent in the fault-injection contract.
            with patch("benchmarks.v6_live_forks.controller.os.killpg", side_effect=PermissionError(1,"injected")):
                try:
                    close(worker)
                except PermissionError:
                    assert state != "closed"
                else:
                    assert state == "closed" and sock.fileno() == -1
    return ["open error propagated","unread-data error propagated","closed peer descriptors released"]


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    assert sys.platform=="darwin"
    with compute_slot("Mac fork cleanup and fresh clock-debit qualification"):
        checks=qualify()
        print(json.dumps(checks),flush=True)
        with patch.object(ChildWorker,"close",close):
            extra_time_forks.run(path)
