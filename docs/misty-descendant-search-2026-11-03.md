# Descendant search: controlled preflight

The completed idle-budget candidate scored 19/24 against frozen Linux Adaptive
and 15/24 against its Misty parent. A separate native diagnostic then reproduced
an expansion restriction: the existing knowledge mask excludes tested forward
descendants from depth four onward. Neither result proves that removing the
mask will improve play.

This candidate changes one field on the completed idle-budget parent:
`V2Profile.kluss_k`, from `2` to `None`. With fresh search roots and subtree
carryover disabled, that allows the solver to select any forward descendant of
the sampled roots. All roots share the current player's infoset. It does not
construct additional off-infoset roots or reproduce the full paper's subgame
construction and guarantees.

The native runtime, evaluator, 32-root sample, 262,144-board cap, 8,192-node cap,
adaptive five-second turn ceiling, reserve rules and guards stay unchanged.
The flag is `--root-descendant-search`; without it, the entrypoint executes the
unchanged idle-budget parent. The existing parent flags are required when it is
enabled. No defaults or frozen files were edited.

## Registered diagnostic

Job: `sketch5-misty-descendant-preflight-v1`.
Protocol: [preflight plan](../benchmarks/plans/sketch5-misty-descendant-preflight-2026-11-03-v1.json).
Runner: [preflight.py](../benchmarks/misty_descendant_search/preflight.py).

Eleven isolated processes run sequentially under the Sketch5 source and compute
locks, with the same CPU affinity and memory limits as the preceding cohort:

1. One process runs six configuration and actual entrypoint tests.
2. Four whole-controller processes compare the parent and disabled candidate on
   two fresh seeds. Eight fixed iterations run within the ordinary turn budget.
   Moves, roots, policies, RNG, guards and commit stages must match exactly.
3. Six solver processes compare parent, disabled and enabled arms on two other
   fresh seeds. The first four events of the registered private history produce
   a complete, untruncated input belief. Every arm uses 32 roots, 128 fixed
   iterations and the existing node cap. These diagnostic-only calls have a
   60-second deadline; this does not increase the production turn allowance.

The solver comparison requires identical private input, starting RNG and sampled
root FENs. The disabled arm must match its parent exactly. The enabled arm must
complete its legal, normalized policy and guards without interruption, and
expand at depth four or deeper in at least one of the two declared cases. The
parent's selection must remain at depth three or less. All arms use identical
read-only depth instrumentation. These criteria test mechanism, not strength.

Any failed process, input mismatch, timeout, memory failure or missing mechanism
stops the protocol. All failures remain recorded; there are no alternate seeds,
changed iteration limits or additional cases within this study. A pass still
requires independent audit and a separate safety/strength protocol. No games,
100-game confirmation, arena upload or default promotion start automatically.

## Why this comparison matters

The earlier search experiment used different root samples across arms on the
same history, obscuring the intervention's effect. This diagnostic checks root
and RNG identity explicitly. Deeper expansion might improve tactics, but it can
also spend scarce time on inaccurate leaf estimates or reduce solving work.
Only subsequent matched-budget games can establish whether it helps the bot.


## Terminal result at 13:10 UTC

The job exited 1 and its process was verified absent. Six entrypoint/configuration
tests passed, then the bounded admission wait expired before the first controller
comparison. All 44 samples were ineligible: load ranged from 396.3 to 527.8
(limit 192), and CPU pressure from 14.87% to 48.32% (limit 10%). The final sample
was at 880.17 seconds; another complete 20-second sample would have exceeded the
900-second bound. No controller or solver process ran, and there were no games.

The independent [host-stop review](../results/misty-v1-opponents-review-2026-11-03/descendant-preflight-host-stop-review-v1.json)
verified the terminal status, sole attempt, raw admission calculations, provenance
and absence of a passing gate. Its successful audit is not a passed preflight.
This failed attempt remains immutable. A fresh protocol/version with fresh seeds
may be considered after host availability is observed, retaining every resource,
admission and mechanism requirement. There is no automatic retry or strength run.

## Separate local correctness diagnostic

After the user resumed the goal, Sketch5 still failed the unchanged load and
pressure checks at 16:25 UTC. The repository explicitly supports local builds and
tests. A new [Mac diagnostic](../benchmarks/plans/macos-misty-descendant-diagnostic-2026-11-03-v1.json)
uses that backend without relocating or modifying the failed Linux study.

The isolated build reconstructs the same source, verifies all 164 source hashes
against the frozen Linux runtime, and compiles a new Mac native module. It uses
the official Stockfish 18 Apple Silicon artifact, verified against its release
SHA-256. Compiler, dependencies and new binary hashes are recorded separately.
Builds use two workers; probes run sequentially with four Rayon threads, one
OpenBLAS thread, nice 10 and a 6 GiB aggregate RSS watchdog under the local compute
lock. The entire study is bounded to 30 minutes. macOS has no equivalent registered
CPU affinity or Linux address-space check, so no timing equivalence is claimed.

Six configuration checks precede six solver processes using unused seeds 1661101
and 1661102. The unchanged solver probe uses 128 iterations, 32 roots, the 8192-node
cap and the same 60-second diagnostic deadline. Parent/default-off parity and
identical private inputs and roots are required; at least one enabled case must
expand at depth four or deeper. A failure stops the study without alternate seeds.
The Linux whole-controller probe is not ported: its telemetry reads `/proc`.

This is mechanism evidence only. It neither passes the Linux preflight nor
authorizes strength games, promotion or upload. The original 100 remains stopped.

Completed at 16:33 UTC with exit 0. The new runtime used Python 3.14.0, Rust 1.87.0,
NumPy 2.4.6, chess 1.11.2 and the system allocator. All six entrypoint tests and
all six solver processes passed. Both seeds used the same complete 302-world
belief and 32 identical sampled roots across arms; the disabled feature matched
the parent fingerprint exactly. At seed 1661101 the parent/candidate maximum
expansion depths were 3/4, failed selections 5/0 and tree sizes 3911/4072. At seed
1661102 they were 3/6, 4/0 and 3991/4149. Every solver completed 128 iterations.
The policy weights changed, but every arm still committed `d7d5`.

The [independent completion review](../results/misty-v1-opponents-review-2026-11-03/macos-descendant-completion-review-v1.json)
rehashes source/runtime/evaluator artifacts, checks all 13 process records and
all six outputs, compares private inputs and full root lists, and verifies that
every sampled board matches every visible square. Peak sampled aggregate RSS
was about 559 MiB, during compilation. Neither this memory observation nor the
local elapsed times establish equivalent behavior under the Linux constraints.
The local process and compute lock are now released. Linux validation is still
the next required step before a strength study.

## Local interruption diagnostic

The separate [V2 protocol](../benchmarks/plans/macos-misty-descendant-interruption-2026-11-03-v2.json)
tests whether deeper expansion can safely return a saved policy after reaching
the existing 8192-node cap or an injected search deadline. It uses the same
source-matched Mac runtime and candidate, 32 paired roots, 4096 requested solver
iterations and a five-second final turn deadline. Four fresh seeds produce eight
sequential parent/candidate processes on the same private-history position.

V1 stopped before completing its first comparison because the execution sandbox
denied `ps`, which the process-tree memory monitor requires. Its attempt and
[failure review](../results/misty-v1-opponents-review-2026-11-03/macos-descendant-stress-sandbox-stop-v1.json)
remain intact. V2 changed the execution permission context and used fresh seeds;
it did not disable the monitor or change the candidate, limits or acceptance
criteria.

V2 completed at 16:46 UTC with exit 0. All eight processes and the independent
[completion audit](../results/misty-v1-opponents-review-2026-11-03/macos-descendant-interruption-completion-v2.json)
passed. Both enabled capacity probes recovered from an actual node-cap
interruption after 256 completed iterations. Their paired parents reached the
same cap after 352 and 384 iterations. All four injected-deadline probes retained
the checkpoint saved at iteration 64. Every output was a legal normalized policy
from the current snapshot; all guards completed and every final move was `d7d5`.
Peak observed process-tree RSS was 498,155,520 bytes.

This establishes saved-policy behavior in one position and reveals a tradeoff:
deeper expansion uses the node budget with fewer completed solver iterations.
It does not establish which policy plays better. The deadline injection occurs
immediately after saving iteration 64 and leaves the original final deadline
unchanged; it therefore does not simulate a real turn ending with only the
150 ms commit reserve. No strength games, Linux gate advancement, default change
or submission follow from this local result. The original 100-game run remains
stopped under the user's 20-game amendment.
