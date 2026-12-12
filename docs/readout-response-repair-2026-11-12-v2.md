# Readout/response diagnostic: startup repair

The V1 toy arithmetic and information-set response contracts passed. Every
private worker then failed before constructing a bot because the coordinator
had not created `startup-slots/0` and `startup-slots/1`. No native search ran;
all eight attempted private exports and errors remain preserved. This is an
engineering failure, not a bot or scientific result.

V2 retains the exact probe, analysis, frozen actor, resource budgets and gates
from [V1](readout-response-diagnostic-2026-11-12.md). The only execution repair is
creating the registered lock files before dispatch. It also runs the existing
startup-slot concurrency/failure-release contracts before any bot construction.
Eight new unique nonteacher families use SHA256 ordering seed95920000 and the
same fixed plies. V1 families remain excluded without replacement or rerolls.

New plan `benchmarks/plans/sketch5-readout-response-2026-11-12-v2.json`;
new output `results/sketch5-readout-response-2026-11-12-v2`.
Use `scripts/remote_readout_status_v2.py`. No automatic games or playing changes.
