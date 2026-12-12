# Misty fidelity audit — October 29, 2026

The engine integration is faithful to the pinned **core strategy**, with newly
verified state and fixed-work decision parity. It is not an exact reproduction
of Misty's production service, resource envelope, or self-play clock accounting.
The first game of the new comparison exposed a material resource mismatch in
our experiment. It does not establish that Misty is a weaker chess player.

## What happened to the 72 games

They were scheduled sequentially, with 24 games in each of three matchups. All
11 harness regressions and six eight-ply smoke games passed. The first full game,
1021101 with Misty as Black against auxiliary recovery, crashed after 83 accepted
plies. The runner then stopped as preregistered for an unexpected process exit.
The other **71 games were not played**. There is no complete color pair.

The October 25 Sketch5 timed-parallel calibration failed its work-stability
criteria at both two and four concurrent games. For example, one two-lane group
completed only 0.865 times its sequential iteration count. Aggregate decision
throughput increased, but stable latency did not establish equal search work.
The later Misty fixed-work parallel probe passed; it cannot approve timed games.
See `results/sketch5-parallel-2026-10-25/micro-summary.json` and
`results/sketch5-misty-root-diagnostic-2026-10-29/comparison.json`.

The crash reports `memory allocation of 939524096 bytes failed` (896 MiB).
Misty still had 52.374 seconds at the failed prompt. Its last completed opponent
update retained 15,956,987 states; the next own-move update retained 13,870,660.
The subsequent opponent update has no completion event and search never began.
The auxiliary opponent used neither fallback nor recovery in this game.

Our worker imposes an **8 GiB per-process virtual-address-space ceiling**. The
upstream production factory retains the same 16-million-state cap but documents
a peak of **8.9 GB resident memory on a 24 GB machine** in its own 40-game test
(`scripts/live_move_worker.py:1595–1604` at the pinned revision). That historical
claim is upstream's evidence, not a measurement we reproduced. It nevertheless
made an 8 GiB address-space limit an unsuitable assumption of sufficient memory.
We should have resolved this mismatch before scheduling the comparison.

The sampled process-tree RSS of about 5.90 GiB does not contradict an allocation
failure: RSS and per-process virtual address space are different measurements.
The failure is consistent with our ceiling; the saved logs do not prove physical
host-RAM exhaustion or identify the precise allocation site.

The cap is also not a peak-memory guarantee. `fow_rust/src/lib.rs:178–219` allows
temporary successor storage above 2K before periodic compaction; final
compaction returns K. The old pool remains alive during expansion, and hash
tables, compaction hashes and the output vector add overhead. Setting K to
16 million does not mean only 16 million packed boards ever occupy memory.

## Verified fidelity

We did not rewrite Misty. The archive is upstream commit
`5ba2c31e52868ba79e34e3eb2e042e14847ab4a9`, with no differences in any of its
160 tracked files. The only added file is the generated Rust dependency lock,
`fow_rust/Cargo.lock`. The sibling checkout is clean at that same commit.

The remote audit reverified 174 registered hash entries before and after
execution, covering the archived/installed source, Rust extension, Stockfish
18 binary and diagnostic inputs. This is a release Rust build with the Rust
backend required; it is not silently using the Python fallback. We cannot claim
binary equivalence with an unknown hosted deployment, whose build and platform
configuration are not supplied by the public repository.

The direct factory and upstream `_StrategyRuntime` for `python-v2-v1.6` have
matching effective configuration and flags. Both select v1.6, 16 million belief
states, 32 initial search worlds, clock budgeting with a five-second static
fallback, bottom-K expansion, the upstream opening book, Rust search/state,
KLUSS k=2, the same Resolve settings and the same commit/pruning policies.
Search, evaluation and policy source were not changed. Misty's official SF18
build is used; the frozen native opponents retain SF14. This is a whole-engine
comparison, not an isolated test of any one component.

New diagnostic job: `sketch5-misty-fidelity-audit-v1`.
Protocol: `benchmarks/plans/sketch5-misty-fidelity-audit-2026-10-29.json`.
Evidence: `results/sketch5-misty-fidelity-audit-2026-10-29/summary.json`.
It completed successfully on Sketch5 in 42.45 seconds under the existing locks,
affinity and memory limit, without any games or source changes to a bot.

| Private history | Endpoint worlds | State comparisons | Fixed-work move | Differences |
|---|---:|---:|---|---|
| 97102 Black, ply 25 | 5,827 | 25 | f4c1 | None |
| 97102 Black, ply 41 | 193 | 41 | c8c5 | None |
| 97102 White, ply 24 | 22,475 | 24 | c1f4 | None |
| 97102 White, ply 40 | 27 | 40 | c2c5 | None |

For every post-observation state, the entire sorted belief set and observation
history matched between the MIT direct feed and upstream's actual protocol
conversion/transcript feeder. At 128 fixed iterations and equal seeds, chosen
moves, policies, action values, root values, root counts and tree sizes matched.
These are 130 event comparisons across four overlapping historical streams,
not 130 independent tests or new strength games. The earlier rules test also
passed 6,016 observations including castling, promotion and en passant.

## Differences and remaining limits

1. **Production wrapper omitted.** Our adapter calls the strategy directly.
   Upstream's persistent worker projects belief-update cost before each update
   and can raise `BeliefUpdateOverBudget`. That particular path refuses service
   rather than recovering a belief or choosing a backup move. Other worker
   deadline branches, and the one-shot runner, do contain heuristic
   `deadline-guard` moves. Therefore it would be incorrect to say all upstream
   paths lack fallbacks. Copying the projection guard alone would not guarantee
   survival or prevent an address-space allocation failure.

2. **Clock accounting differs.** Upstream `selfplay.py:237–280` debits only
   `pick_move`; observation updates run afterward, outside the timed region.
   Our MIT adapter deliberately charges both queued belief updates and search
   to the player's clock. It also subtracts elapsed update time before passing
   remaining time to the core manager. The production worker restores the
   request's clock before search and has an external watchdog. Thus upstream
   self-play scores, production service behavior and our 180+2 results are not
   interchangeable. Giving free belief updates in our tournament would make
   the native comparison inconsistent.

3. **Private metadata is weaker in the MIT wire.** The adapter supplies a hidden
   capture's landing location only when visible; it always reports a lost own
   piece. The upstream protocol can carry an explicit landing-square constraint.
   This may change compatible sets in ambiguous cases. It can also change
   history fingerprints: nine of the 15 pinned book entries have history keys.
   No claim is made that those entries were suppressed in the crash game; that
   causal question has not been measured. Do not insert referee truth to force
   metadata parity. Any richer inference must be justified from private history.

4. **Seed convention differs.** Production salts the worker seed with game ID
   on reset; our adapter supplies a fresh registered game seed directly. Both
   retain state within the game. The parity diagnostic intentionally aligns the
   effective seed, so it does not reproduce a particular hosted game's randomness.

5. **Parity scope is bounded.** The audit supplies identical MIT-private metadata
   to both paths and disables the production watchdog veto. It compares fixed
   iterations, not wall-time-limited play. It neither audits the private server
   deployment nor establishes full-game or high-memory equivalence. The public
   alias `python-v2-current` maps to v1.1; our explicit v1.6 selection correctly
   matches `python-v2-v1.6`, but does not prove what the live website currently runs.

## Recommendation

Keep the failed run intact. Before a fresh 72-game comparison, separately
calibrate Misty's peak virtual/resident memory and whole-turn costs on long
private histories, and declare an adequate common resource envelope. Preserve
the upstream 16-million profile when measuring that profile; lowering its cap
would be a separately named variant. Mirror or explicitly document the production
deadline contract, and investigate metadata/history-book parity without truth
leakage. Do not simply reroll the crashed seed or treat a higher memory limit as
a fix for the independent belief-update timeout.

No strength games were resumed, defaults changed, or automations restarted.
