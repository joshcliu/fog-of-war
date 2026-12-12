# Catch up one compatible path before broad probability refinement

Status: mechanics passed; the separate 48-filter history comparison completed
and failed useful-coverage/gain gates. See
[history results](endpoint-first-history-results-2026-11-17.md).
Mechanics protocol: `benchmarks/plans/sketch5-endpoint-first-mechanics-2026-11-17-v1.json`.
History protocol: `benchmarks/plans/sketch5-endpoint-first-histories-2026-11-17-v1.json`.
No playing integration. The rationale below is the original prospective design.

The preceding matched-memory study removed memory stops but still left late
observations without current support. The existing priority ranks the next
unnormalized probability contribution. Deep paths multiply many probabilities,
so an old prefix can outrank a nearly current path even when only the latter
would produce an immediately usable hypothesis. This mechanism is plausible
from code and paired traces, not yet established by a schedule experiment.

The proposed single change is a two-phase queue discipline. When the current
endpoint is empty but pending mass remains, prioritize the deepest unfinished
node, using probability within that depth. Keep the existing oldest-work
fairness service. Once any compatible current endpoint exists, return to the
existing global mass priority. Appending observations can put the component back
into catch-up mode. No mass is discarded, normalized early, sampled away or
relabelled as impossible; the completed/unfinished likelihood bounds remain.

This is deliberately not permission to trust the first completed board. The
first path is a bootstrap, and may be a poor posterior representative. Qualification
must verify exact eventual distributions, every pause boundary, observation
appends during backlog, phase transitions and delayed probability arrivals.
Instrumentation should record pending-depth distributions at post-service
checkpoints and time to first current support. Those measurements can distinguish
getting unstuck from merely producing a narrow or misleading forecast.

If mechanics pass, a separate fresh authentic-history comparison should hold
the model, memory admission, total clock and every other queue rule fixed. The
previous useful-posterior and prediction gates remain; count extra index memory,
queue maintenance and all readout cost. There is no strength claim or playing
integration until the resulting component is useful at actual deadlines.
