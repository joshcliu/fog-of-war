# Mixed-action availability: gate failed

The registered Sketch5 audit completed all 40 subprocesses, with no failures.
Every one of the 19 selected private contexts had exact parent/observer parity
in final move, root policy, RNG, tree, belief, commits and guard fingerprints.
The independent closed-file inspection verified all 399 input pins, source
snapshots, complete selection and attempt accounting, raw decision records,
and independently recomputed proposals and gate counts.

| Measure | Result |
| --- | ---: |
| Predetermined eligible private contexts | 19 |
| Policies with at least 5% mass outside the top action | 12 |
| Contexts with at least one stable alternative | 10 |
| All-exit root-game states | 0 |
| All modeled current margins nonnegative | 0 |
| Eligible nontrivial proposals | 0 |
| New games | 0 |

The largest follow probability was exactly one in every context. Each context
had at least one negative alternate-minus-current opponent value; the least
negative worst margin was -0.01585. Thus the zero qualifying count is not a
roundoff effect at the 1e-12 margin tolerance or an arbitrary tiny nonzero
follow probability. The raw top-action mass ranged from 0.2382 to 1.0, with
median 0.8288. Two contexts had a later guard select a different action from
the raw maximum, identically in both arms.

The required four eligible nontrivial proposals were absent, so the gate fails.
There is no mixed playing candidate, safety cohort or strength cohort to launch
from this study. We do not lower the gate, add contexts, or reroll seeds.
The frozen parent, defaults and arena checkpoint are unchanged.

This is evidence about 64-iteration rerooted probes with fresh blueprint state.
It does not establish the frequency of these conditions during full timed games,
prove that mixed strategies cannot help, or measure the exploitability of the
policy. The parent remains Resolve throughout, and current finite-tree margins
are not best-response certificates. These limitations were declared before the
run. The outcome also cannot identify whether a negative margin is caused by
insufficient solve work, approximate alternate values, missing continuations or
a genuinely infeasible target.

The next useful direction is to separate those explanations before changing
the root objective. In particular, a diagnostic that preserves the complete
controller state and previous solve value is more informative than repeatedly
resetting to fresh blueprints. Existing November 2 search-input reviews already
identified that limitation; their failed studies must remain closed. Any new
state-preserving diagnostic needs an explicit different question and a new
protocol, rather than an extension of this failed mixing gate.

Evidence: `results/sketch5-mixed-extraction-2026-11-08-v1/gate.json`,
`comparisons.json`, `closed-inspection.json` and all raw per-process records.
Worker 1371866 exited zero at 2026-11-08T21:03:06.622798Z; it was verified
terminal through the authenticated remote status tool. Linux runtime hashes
were checked on Sketch5 before and after each subprocess; the Mac inspection
did not execute Linux binaries. This is diagnostic progress, not a strength
improvement or attainment of the 18/24 goal.
