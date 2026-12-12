# Misty integration

This adapter benchmarks the public [Misty repository](https://github.com/brianhliou/misty)
without changing its search, belief update, evaluation, or policies. The local
checkout is the sibling directory `../misty`. Pinned upstream revision:
`5ba2c31e52868ba79e34e3eb2e042e14847ab4a9`, profile `v1.6`.

`upstream-5ba2c31.tar.gz` contains the tracked upstream files, including its GPL
license, plus a generated `fow_rust/Cargo.lock` because upstream does not track
one. That lock was resolved with Rust 1.87.0 and is reused by the Linux build.
The source archive SHA is registered in the study protocol. No upstream tracked
files were edited.

## Private information and timing

`adapter.py` implements the MIT `fow` protocol. It receives only private
observations, its own moves, and its clock. It reconstructs its legal action set
from those inputs. Belief updates wait until its clock starts, including updates
after its own previous move. Their elapsed time is deducted from the remaining
clock passed to Misty's existing time manager. No opponent-turn computation is
free. The adapter never receives the true board or the opponent's chosen move.

This uses the core strategy directly, **not the upstream production worker**.
That worker has additional deadline/projection checks. In particular, its
`BeliefUpdateOverBudget` guard refuses an unaffordable update and fails the
request; it does not return a recovered move. Thus this integration preserves
the pinned core algorithm, but is not an exact reproduction of its deployment
wrapper. The timeout review below records the resulting limitation.

Misty can represent castling as king-to-rook; the adapter translates that to MIT's
king-to-destination form. Capture landing location is optional upstream. The MIT
wire does not supply it; the adapter adds it only when visible. Disappearance of
an own piece is always included. No hidden capture metadata is invented.

## Validation and comparison

The [October 29 deep fidelity audit](../../docs/misty-fidelity-audit-2026-10-29.md)
verified the unchanged archive and installed artifacts, and matched full belief
sets plus fixed-work decisions against upstream's production factory/transcript
feeder on four private histories. It also identifies material memory, wrapper,
clock and optional metadata differences. Core parity is not deployment parity.

`validate.py` compares both engines' visibility and legal moves with the MIT
referee over 100 reproducible random histories and special-move fixtures. Truth
is used only in this test driver. The initial local run passed 6,016 observations,
including both en passant captures, castling through attacks and promotion.

Local interface development used Mac Stockfish 14 only for eight-ply smoke
tests; those are **not strength results**. One initial launcher attempt failed
because resolving the Python symlink bypassed its virtualenv. It is preserved
under `results/misty-local-development-2026-10-29/smoke-white`. Corrected White
and Black smoke runs are preserved separately, both with aligned clock telemetry.

The Linux study installs the upstream Stockfish 18 evaluator and mandatory Rust
backend in `.build/misty-5ba2c31-v1`, with hashes copied into the results. Build
caches stay outside the results so fetching replays does not download toolchains.
It compares whole engines with the same
180+2 clock, two physical CPU cores and an 8 GiB address-space ceiling. Misty keeps
its 16-million belief cap and native clock budgeting; Adaptive keeps its frozen
configuration and Stockfish 14. This does not isolate a particular algorithm.
The memory ceiling may constrain Misty: upstream reports some runs above 8 GB.
Any failure is retained and stops the batch, without silently lowering its cap.

The registered protocol is
`benchmarks/plans/sketch5-misty-incumbent-2026-10-29.json`.
Two short protocol games gate 24 complete games (12 color pairs). At least 15
points and zero failures are required for advancement. There is no automatic
promotion or confirmation launch.

## Commands

Run local rules validation after building the sibling checkout's Python/Rust env:

```sh
python3 benchmarks/compute_slot.py --label 'Misty compatibility' -- \
  ../misty/.venv/bin/python benchmarks/misty_bridge/validate.py
```

The one-time dispatcher waits for `sketch5-aux-risk-guard-v1` and an idle server,
then uses the existing remote client to upload and launch the registered study.
It does not change either paused automation. It stops on lost authentication,
changed registered inputs, a duplicate target, or an uncertain predecessor.
Its state is `results/misty-dispatch-2026-10-29/state.json`.
Never launch a second dispatcher or a second copy of the study.

```sh
python3 scripts/remote_compute.py status
python3 scripts/remote_compute.py logs --id sketch5-misty-incumbent-v1
python3 scripts/remote_compute.py fetch
```

After dispatch, study state and all replay evidence live in
`results/sketch5-misty-incumbent-2026-10-29` on Sketch5 (and locally after fetch).

## October 29 timeout and historical-run review

The screen stopped at 7 points from 11 games (6W/2D/3L), including one time
forfeit. It is incomplete and does not qualify for advancement. All attempts
remain preserved. The fixed-work root diagnostic subsequently completed 32/32
checks, with identical policies/tree sizes/values between solo and two-lane
execution. It is not a strength result or approval for parallel timed games.

The interrupted game was 97106 Black, ply 93. Its private observation showed
its king on h6 and an enemy pawn on g6; most of the board was hidden. The last
successful opponent update had enumerated 36,056,139 observation-compatible
successors and deduplicated them to 5,041,666 boards. On the next turn:

| Phase | Evidence |
| --- | --- |
| Clock starts | 49.866 seconds remaining |
| Apply recorded own move | 13.231 seconds; 4,519,493 boards remain |
| Enumerate the opponent's move | No completion event before time forfeit |
| Search for a move | Never reached |

This was nonempty belief growth exceeding the clock, not belief exhaustion.
The configured 16-million-board memory cap was never reached in the completed
updates. Rust `opp_move_core`/`own_move_core` enumerate without cooperative
deadline checks; even the bottom-K cap bounds storage rather than enumeration
time. The adapter deducts belief time only after those calls return, and the
search time manager is consulted later in `pick_move`.

Upstream `scripts/live_move_worker.py`, at pinned revision `5ba2c31`, explicitly
documents the same failure and projects observation costs using pool size and
a measured per-world rate. Its response is an explicit failed request and
session invalidation. Copying that guard alone would make the error clearer,
but would not prevent a loss. The MIT adapter currently lacks this guard.

Across 346 completed decisions, mean total time was 5.51 seconds, the median
5.00, and the 95th percentile 11.32. Six completed belief updates exceeded one
second; three exceeded five. These statistics exclude the interrupted final
turn. Twenty-eight completed decisions exceeded ten seconds. There is also
work outside the solver loop: root preparation, atomic solver operations and
post-search material/king-risk guards. Existing telemetry does not isolate their
individual contributions, so the additional overhead should be instrumented
before attributing it to a particular guard.

The old runs constrain the proposed repair:

| Earlier candidate | Result against frozen Linux Adaptive | Relevant evidence |
| --- | --- | --- |
| Exact support with resumable enumeration | 10.5/24 | 13/24 games stalled at the capacity limit; 232/859 decisions used fallback |
| Saved-backlog replay | 12/24 | 77/1,002 fallbacks; replay could remain many private operations behind |
| Checked auxiliary recovery | 58/100 | 24 recovered search decisions; zero forfeits; paired interval 49–67%, below advancement criterion |
| Whole-turn adaptive timing | 12/24 | All 1,093 logged decisions below five seconds; zero forfeits, no strength improvement established |

These are different candidates and seed sets, not a causal ablation of recovery
or a ranking by score. They support prioritizing a usable current belief over
preserving an arbitrarily large stale backlog.

The initial recommendation, superseded by the result and user direction below,
was to use a shared whole-turn
deadline; update a small independent backup to the current private-history
endpoint first; make main Rust enumeration interruptible in bounded chunks; and
use only completed, current-compatible beliefs for search. An interrupted
operation must retain its cursor and distinguish old boards from updated boards.
Never publish a partially updated pool as if it were complete or revive stale
boards. If a compatible subset is used, label it approximate rather than full
support. Reserve time for choosing/checking/emitting a legal move. The backup
trigger must include an unaffordable main update, not only an empty pool.

Before strength games, replay the failure privately as a development case, test
interruptions and low-clock boundaries on fresh held-out histories, verify
default-off parity and clock accounting, then run short-clock safety games.
Freeze the common clock repair for both sides before separately testing backup
recovery and 256 roots; otherwise the clock change confounds either comparison.
Do not silently continue or change the stopped original cohort.

There is a separate tactical issue worth diagnosing: in 97104 White, the sequence
was `e4 d5 exd5 Qxd5 d4 Qa5 Be3`, and White left its king capturable along
a5–e1. Misty had eight belief worlds and a 32-root cap at its final decision;
the queen was hidden in White's observation. More root capacity alone cannot
add worlds here. Whether the value calculation or a commit guard caused the
choice requires a private-history replay with guard-level telemetry; it has
not been established by the saved top-three values.

Saved timing evidence can be regenerated without running an engine:

```sh
python3 benchmarks/misty_bridge/audit_timings.py
```

It writes `results/misty-followup-preparation-2026-10-29/timing-audit.json`,
including hashes, the interrupted phase, completed-decision statistics and
fixed-work root costs. At 128 iterations, the two positions that actually used
256 roots took about 5.09/5.44 seconds versus 3.75/4.35 at 32 roots in solo
probes. Other probe beliefs had only 27 or 193 boards. These short historical
probes do not reproduce a whole live game's caches, nor establish stronger play.

### Recovery experiment and architectural reset

The separate opt-in supervisor in `benchmarks/misty_variants/recovery.py` was
implemented and tested remotely as `sketch5-misty-recovery-v1`. It cancels isolated
workers at deadlines and transfers validated current backup boards; it does not
add cooperative interruption to upstream Rust enumeration. Disabled mode delegates
to the unchanged adapter. No upstream source or default bot changed.

Regression checks passed, but the historical mechanism gate failed: two natural
recoveries, 245/277 turns with a current endpoint (88.45% versus the required 95%).
The former 97106 Black timeout history continued after recovery. In 97103 Black,
a projected-cost refusal transferred 772 backup boards at ply 23, then both
beliefs exhausted at ply 29; 32 later turns lacked current support. This does not
establish which missing hypothesis caused depletion. No safety or strength games
launched. See `results/sketch5-misty-recovery-2026-10-29/mechanism/gate.json` and
the preregistered `benchmarks/plans/sketch5-misty-recovery-2026-10-29.json`.

The user then stopped further investment in this hybrid and requested a coherent
bot design using Misty and historical results as evidence. Preserve this failed
attempt; do not loosen its gate, rerun its histories, or treat the old repair
recommendation above as the current plan. Both automations remain paused.
