"""A late kernel stop may finish between turns without charging either player's bank."""
import time

from benchmarks.v7_opening_clocks.isolated_bank_study import ObservedStops
from benchmarks.v6_misty_transfers.isolation import snapshot


class PatientStops(ObservedStops):
    def freeze(self):
        try:
            return super().freeze()
        except RuntimeError as exc:
            if str(exc) != "Bot group did not stop" or not self.frozen:
                raise
        original = self.events[-1]["controlError"]
        started = time.monotonic()
        until = started + 8.
        prior = None
        while time.monotonic() < until:
            rows = snapshot(self.proc)
            if rows and all(r["state"] in ("T", "t", "Z") for r in rows):
                cpu = {r["pid"]: r["cpuSeconds"] for r in rows}
                if self.proc.pid in cpu and cpu == prior:
                    self.events.append(dict(operation="freeze", side=self.side, at=time.monotonic(),
                        processes=rows, sampledRssBytes=sum(r["rssBytes"] for r in rows),
                        totalCpuSeconds=sum(cpu.values()), extensionSeconds=time.monotonic()-started,
                        originalError=original["error"]))
                    return
                prior = cpu
            else:
                prior = None
            time.sleep(.01)
        self.events.append(dict(unresolvedStop=True, side=self.side, at=time.monotonic()))
        raise RuntimeError("Bot group did not settle during the eight-second extension")
