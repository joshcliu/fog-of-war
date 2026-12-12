# Separating search refinement and leaf selection

## Completed diagnostic: failed emergency-count gate

V2 terminated at 21:44 UTC after all 34 processes and all 380 private decisions.
The [independent evidence audit](../results/misty-search-factorial-review-2026-11-02/final-audit.json)
passed its accounting and integrity checks; the diagnostic itself **failed**.
No strength games are authorized, and no failed stream or seed will be rerolled.

| Arm | Decisions | Emergency choices | Mean seconds | Mean iterations | Mean nodes |
| --- | ---: | ---: | ---: | ---: | ---: |
| B | 95 | 0 | 3.562 | 12,158 | 6,591 |
| R | 95 | 0 | 4.619 | 19,547 | 6,881 |
| S | 95 | 1 | 2.849 | 182 | 7,318 |
| RS | 95 | 1 | 4.583 | 8,845 | 7,874 |

These are teacher-forced history measurements, not games or speedup estimates.
All timing, memory, snapshot and required-guard checks passed. The fixed capacity
fixture completed 256 iterations for B versus 1,024 for R. In the opening
selection fixture B/R retained 129 nodes; S reached 7,556 and RS reached 7,950.
All four forced-deadline checks retained the completed policy.

Both extra emergencies occurred at ply 41 of `1402110-black`. S and RS reached
their unchanged one-second belief allowance with zero current worlds and an
unfinished enumeration, despite a total turn allowance of 4.354 seconds. They
recovered current worlds at ply 43 (S: 220, RS: 16). B and R had 640 and 516
worlds at ply 41. Thus this was a temporary unpublished belief, not a proven
contradiction or a search timeout. No evaluator restart or error was reported.

Only 65–66 of 95 belief sizes and 10–12 root samples matched B in the variants.
Wall-time-bounded enumeration and changed random consumption complicate causal
attribution; the evidence does not prove that soft selection intrinsically
damages belief maintenance. It does fail the registered gate. R's individually
clean histories do not turn this failed all-arm cohort into a passed study.
The runner stopped before its final remote artifact rehash; the audit verified
all 45 available local registered files and explicitly identifies the 213
remote-only artifacts. The independent confirmation continuation subsequently
rehashed the diagnostic artifacts and both manifests under its lock. That check
passed; it does not reverse this failed gate.

The [input-comparability audit](../results/misty-search-factorial-review-2026-11-02/input-comparability.json)
also located the first divergence. In every history and variant, the first
different root set occurred while both beliefs were fully enumerated with equal
world counts: plies 10, 7, 10 and 3 in the four histories. This precedes the first
different support sizes, which appeared at plies 46, 23, 20 and 21–23. The
source uses mutable random state for both sampling and search, but the records
do not include world ordering or RNG checkpoints, so they cannot identify the
exact cause of the first sampling difference. Equal input observations and seeds
did not hold the search's actual board input fixed across turns.

A reproducible [input audit](../results/misty-search-factorial-review-2026-11-02/reproducible-input-audit-v1.json)
now separates changes in root order from changes in the sampled set. It verifies
the protocol, registered private cases and raw telemetry against the completed
integrity audit, without running any bot. Each variant matched B's root multiset
on 21 decisions, but matched its ordering on only 10–12. There were 9–11
order-only differences per variant. In the first White history, S and RS already
changed root order at ply 2; the first different root set was at ply 10.
All three variants had 42 different sampled sets while both beliefs reported
exact coverage and equal counts. The two emergency rows are excluded from root
comparisons rather than treated as searches with empty samples.

To reproduce the audit, choose a new report path; existing reports are immutable:

```sh
python3 benchmarks/audit_misty_search_inputs.py \
  --plan benchmarks/plans/sketch5-misty-search-factorial-diagnostic-2026-11-02-v2.json \
  --integrity-audit results/misty-search-factorial-review-2026-11-02/final-audit.json \
  --report /tmp/misty-input-audit-new.json
```

For a subsequent search-only mechanism test, copy the same current-world list,
ordered root sample, private histories, policy state and RNG states into every
arm. Compare fixed work separately from matched deadlines, then verify the real
controller on unused histories. These are design requirements, not a new passed
gate or authorization to rerun the failed streams as validation. Current
confirmation games remain excluded from feature selection and tuning.

The clean interception boundary in the pinned code is the call from
`engine_v2.choose_move` to `solve_multiroot_rust_tree`, after root sampling.
The parent disables both forms of native tree/infoset carryover, so its fresh
solve can use a newly constructed EqEngine with the same RNG input. That does
not make all other state disposable: the CarryoverBlueprint stores the previous
root value and optional value/reach maps, and the Stockfish wrapper and process
have caches. Any replay harness must explicitly restore or standardize those
states and label the resulting scope; replacing roots alone is insufficient.
The reusable audit is implemented. A full state-restoring replay harness is
not implemented or validated yet.

The source/paper review found a distinct
[knowledge-distance versus depth mismatch](misty-kluss-semantics-2026-11-02.md).
That is a follow-up lead, not permission to alter the current confirmation.

## Original design and execution record

This is a registered **diagnostic**, prepared while the unchanged 18.5/24 bot's
THP-repaired safety/100-game pipeline was running. The confirmation subsequently
stopped at a between-game host-admission wait, after 11 clean normal-clock games.
Its stopped-cohort audit passed; its candidate remains unchanged. V2 of this
diagnostic is ready for a separate remote validity run, not strength games.
No current confirmation replay, move, value or outcome selected these features.
The diagnostic must acquire the remote source and compute locks independently.

## Why these changes

The completed parent screen exposed spare search time in 359 of 843 searched
decisions. Earlier controlled probes identified two different stopping points:
the 8,192-node capacity guard and a restricted leaf-selection walk that returned
no expandable node. Those probes showed that refinement could continue from
224 to 1,024 iterations without growing a full tree, and soft selection could
expand an opening tree from 129 to 7,938 nodes. These are mechanism results,
not evidence of stronger play.

The existing soft-selection adapter also required refinement. Reusing it as a
"soft-only" candidate would confound the changes. The new adapter separates them:

| Arm | After tree capacity | When restricted leaf selection fails |
| --- | --- | --- |
| B: frozen 18.5/24 parent | Existing stop | Existing behavior |
| R | Freeze growth, continue solving | Existing behavior |
| S | Existing stop | Upstream soft neighborhood fallback |
| RS | Freeze growth, continue solving | Upstream soft neighborhood fallback |

B, R and RS retain their existing entry points and frozen runtime manifests.
Only S needs a new wrapper. Its enabled branch installs the existing
`SoftController` on the ordinary all-game-resolving configuration; its disabled
branch execs B. It rejects refinement flags and source-overlay arguments. No
native code, evaluator, belief algorithm, sampler, clock formula or guard changes.
All arms retain 32 roots, an 8,192-node ceiling, a 262,144-world belief cap and
the capped five-second adaptive controller.

R may improve convergence on the same approximate game, or amplify imperfect
leaf values. S may reveal useful continuations, or spend the budget on expansion
at the expense of solving. The combined arm tests whether these compete or
complement each other. Four noisy game scores alone cannot establish an interaction.

## Registered validity study

- Protocol: `benchmarks/plans/sketch5-misty-search-factorial-diagnostic-2026-11-02-v2.json`.
- Runner: `benchmarks/run_misty_search_factorial_diagnostic.py`.
- Intended job: `sketch5-misty-search-factorial-diagnostic-v2`.
- Output: `results/sketch5-misty-search-factorial-diagnostic-2026-11-02-v2`.
- Maximum 3,600 seconds, one sequential pinned lane, original memory limits,
  source lock and parent compute lock; process-local THP disabled as in the new
  confirmation. No build, GPU, extra timed worker, or strength games.

The gates check exact disabled command delegation, B/R parity before capacity,
the unchanged policy/value prefix before R freezes growth, independently useful
S expansion, and preservation of the last complete policy at an injected
deadline for every arm. Real protocol launches exercise all four production
commands plus the disabled wrapper. Original development fixtures are explicitly
regressions. The capacity fixture disables KLUSS filtering, uses a zero
purification-support limit and passes the private legal mask, exactly as in the
earlier capacity diagnostic. These are not production settings.

The final gate uses four additional private histories from the completed parent
screen: 1402111 White/Black, 1402101 White and 1402110 Black. Use up to 24 decisions
per history: 95 decisions per arm, 380 total. The black 1402111 game ends before
a 24th decision; its complete 23-decision prefix remains included. The selection
was fixed before running the new probes, with no replacement for a short game.
Prior aggregate telemetry is not claimed unseen.

Inputs contain only each player's wire observations, original clock prompts and
recorded own moves. The diagnostic teacher-forces those recorded moves, so the
four arms encounter the same subsequent private history even if their proposed
actions differ. Counterfactual proposals are not played. There are no full-board
positions or opponent moves in the probe input. This validates mechanics and
budgets, not counterfactual game outcomes.

Require current belief endpoint/digest, legal moves, a completed required king
scan, unchanged input on optional guard cancellation, at most 100 ms internal
overrun, measured address space below 6 GiB, and no extra emergency decisions
per history relative to B. Rotate arm order by history. All source, runtime and
input hashes are checked before and after. Any gate failure stops for review;
there are no retries, substituted histories or strength games in this runner.

Local preparation parsed the new Python and checked available source hashes.
The remote diagnostic was dispatched at 21:18 UTC and verified live at 21:19 UTC
(PID 2188952), after provenance, disabled-command, fixed-work mechanism and forced
deadline gates. It was finishing actual production-command validation before
private-history checks. This is partial diagnostic progress, not a passing final
gate or strength result. No engine test ran locally or alongside the confirmation.

Before dispatch, code review caught a V1 harness mismatch: the new capacity
probe had accidentally forwarded the production KLUSS filter, whereas the old
capacity probe used the default `None`. That could confuse a selection stall
with a capacity stop. V2 restores the exact original capacity-probe arguments,
asserts those parameters explicitly, and uses new diagnostic seeds 1610101–
1610604. Production-scope probes and all candidate commands are unchanged.
V1 was never uploaded or run; its registration and source snapshots remain in
`results/misty-search-factorial-review-2026-11-02/prelaunch-v1`.

The validity runner is a bounded diagnostic with no strength games. Shared-host
pressure is a limitation, not an excuse to drop failed timing checks: fixed-work
results cannot claim speedups, and all private-clock contracts must still pass.
It does not change or waive the separate match-admission requirements.

## Subsequent strength comparison

Only after this diagnostic and its audit pass should a separate game protocol
be frozen. It should use eight safety games per new arm, then complete 24 normal
180+2 games for each eligible arm, including a fresh B control in the same THP
environment. Interleave complete color pairs using a predetermined rotating arm
order; keep timed games sequential. Shared seed numbers control scheduling and
random initialization imperfectly because policies produce different trajectories.

Compare both absolute performance against frozen Linux Adaptive and the paired
difference from B. Complete all eligible arms before selecting at most one
successor. A clean 15/24 is the historical advancement gate; 20/24 is the current
goal milestone. Neither replaces the successor's own fresh 100-game confirmation,
independent replication or other-opponent checks. Do not extract a favorable
24-game subset from the current confirmation. No strength seeds are reserved yet.
