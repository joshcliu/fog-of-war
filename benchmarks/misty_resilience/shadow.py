"""Independent small exact-history cursor, never cloned from a depleted pool.

Each output is a full-history witness but retention is still lossy. This cannot
guarantee survival forever. Search never reads pending or old-endpoint worlds.
"""
import time
from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator


class ShadowBelief:
    def __init__(self, side, seed):
        self.ledger = LedgerEnumerator(side, seed ^ 0x534841444F57, capacity=4096)
        self.copied = 0

    def advance(self, main, end):
        start = time.monotonic()
        # Copy exact private event tuples only. Native append is cooperative:
        # old outputs remain unpublishable while their suffix is unfinished.
        while self.copied < len(main.events) and time.monotonic() < end:
            event = main.events[self.copied]
            import hashlib, json
            self.ledger.native.append(*event)
            self.ledger.events.append(event)
            self.ledger.digest = hashlib.sha256(bytes.fromhex(self.ledger.digest)
                + json.dumps(event, separators=(',', ':')).encode()).hexdigest()
            self.ledger.snapshot = None
            self.copied += 1
        slices = self.ledger.advance(end) if self.copied == len(main.events) else []
        ready = self.ready(main)
        return dict(seconds=time.monotonic()-start, slices=slices, copiedEvents=self.copied,
                    ready=ready, worlds=self.ledger.size if ready else 0,
                    complete=self.ledger.native.finished(), truncated=self.ledger.native.stats()[4])

    def ready(self, main):
        if self.copied != len(main.events) or self.ledger.snapshot is None or not self.ledger.size:
            return False
        self.ledger.validate(self.ledger.snapshot)
        if self.ledger.digest != main.digest:
            raise ValueError('Shadow cursor private-history mismatch')
        return True
