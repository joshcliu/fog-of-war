# Targeted tree refinement — November 2, 2026

The patch is implemented and passed its mechanism diagnostic. The game evaluation
stopped during safety because the frozen opponent failed to initialize. No
normal-clock strength games have run for this patch, and the 20/24 goal remains
unmet. The preceding all-game-resolving candidate finished a clean 18.5/24.

## Exact change

On the fixed all-game-resolving parent, the existing 8,192-node limit now stops
further tree expansion while equilibrium updates continue until the same deadline.
The original allocation backstop remains. No roots, belief limits, evaluator,
clocks or native binary changed. The patch is opt-in and isolated from the default.
It can improve convergence on the existing tree; it cannot add tactical depth or
recover missing belief support. More iterations may reinforce inaccurate values.

## Validation

- Both frozen/off/on fixed-work parity groups matched exactly below the capacity
  limit, including actions, policies, roots, RNG and king-risk outputs.
- In two capacity cases the control stopped at 224 iterations; the candidate
  completed 1,024 while keeping the tree fixed at 7,965 and 7,955 nodes. Policies
  changed, but those two final actions did not.
- Two controlled deadlines retained the last completed 320-iteration policy.
- Four private-history pairs covered 96 decisions per arm. The control recorded
  17 capacity aborts; the candidate recorded none and refined 24 decisions after
  freezing. Neither arm had emergencies or timing overruns.
- The initial diagnostic dispatch failed before tests because a client-generated
  prerequisite audit was placed under an intentionally excluded server-owned
  folder. Its evidence is preserved. A separate version with fresh seeds used
  byte-identical audit inputs in a distinct analysis folder and passed.

These results validate the mechanism; they do not prove better play.

## Stopped safety cohort

The first pair, seed 1431101, produced two clean wins. At seed 1431102 Black,
the frozen incumbent was White and exited before ready at about 10.034 seconds:
`obscuro: Stockfish deadline`. The candidate had received no decision prompt.
The runner correctly stopped. The raw referee result is a candidate win by
opponent forfeit, but it is not counted as strength evidence. No game was rerolled.

The frozen native evaluator shares an internal ten-second startup deadline across
its `uciok` and `readyok` handshake. The official referee allows fifteen seconds;
no timeout was extended. A separate twelve-launch startup-only diagnostic, with
unchanged executable, flags and deadlines, reproduced the same failure once.
Successful starts ranged from about 0.23 to 7.26 seconds.

Host snapshots showed load averages near 499 and 468 on a 256-logical-CPU host,
roughly 44–46% system CPU pressure, and substantial memory compaction. These are
system-wide observations, not proof that a particular host event caused the failed
handshake. The exact UCI phase was not recorded by the frozen bot.

## Next action and evidence

Keep the candidate and failed cohort frozen. Before another game cohort, define a
bounded resource-readiness check independently of game outcomes, preserving both
binaries and time limits. Do not retry failed seeds, silently discard forfeits or
claim that successful restarts resolved an intermittent failure. Both scheduled
automations remain paused.

- Diagnostic: `results/sketch5-misty-tree-refinement-diagnostic-2026-11-02-v2/`
- Failed safety cohort: `results/sketch5-misty-tree-refinement-games-2026-11-02-v1/`
- Startup checks: `results/sketch5-incumbent-startup-audit-2026-11-02-v1/`
- Reviews: `results/misty-tree-refinement-review-2026-11-02/`
- Patch: `benchmarks/misty_tree_refinement/patch.py`

## Fresh cohort with bounded host admission

Protocol `benchmarks/plans/sketch5-misty-tree-refinement-host-games-2026-11-02-v2.json`
was registered before dispatch. The same candidate, frozen opponent and clocks
are retained. A read-only gate requires three consecutive twenty-second samples:
load per logical CPU at most 0.75, CPU pressure at most 10%, memory full pressure
at most 0.5%, and each allocated logical CPU at least 80% idle. Four startup-only
incumbent trials must then finish within two seconds each; the native ten-second
and referee fifteen-second limits remain unchanged. The resource gate repeats
before each game. Waits are bounded to fifteen minutes per gate and one hour
total. This is conservative admission, not a demonstrated cure for the failure.

Fresh startup seeds are 1450101–1450104; eight safety games use pairs
1451101–1451104, followed conditionally by 24 normal-clock games with pairs
1452101–1452112. No candidate changes, retries, rerolls or automatic confirmation.
The job was verified live at 10:39 UTC, still waiting before the first startup.
The core completion auditor is supplemented by `benchmarks/host_admission_audit.py`,
which independently recomputes the saved admission measurements after completion.
Its preparation is not evidence that the live cohort has passed.

The admission attempt ended at 10:41:55 UTC without starting a bot or game. All
44 samples failed overall, and all 44 failed the allocated-CPU idle criterion;
41 failed load, 33 CPU pressure and 18 memory pressure. The worker was verified
absent at 10:42:11 UTC. The ten parser/gate checks passed, and a separate local
saved-data audit recomputed every raw measurement exactly. This is an
infrastructure availability result, not a candidate loss or strength score.
The record is `results/misty-tree-refinement-review-2026-11-02/host-admission-v2-review.json`.

While waiting, two older private histories were inspected and archived in
`results/misty-tree-refinement-review-2026-11-02/draw-and-commit-notes.json`.
One queen ending drew by repetition with three current worlds and a high recorded
action value. A loss had valid search support but some chosen actions were below
other recorded action values; upstream selects a purified policy and then applies
guards, so this alone does not establish a bug. Repetition requires trajectory
information: repeated private views cannot certify identical full boards. Neither
observation has been converted into a new feature or strength claim.
