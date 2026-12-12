# Recovery continuations and checkpoint scheduling — November 3, 2026

This continues the [checkpoint recovery study](checkpoint-recovery-local-research-2026-11-03.md).
The user authorized local simulations while Sketch5 is occupied. These are
private-history mechanism experiments, not games or estimates of playing strength.
No playing controller, frozen artifact, default, remote job or automation changed.

## Strict replay: preserve unfinished paths

The old recovery cursor bounds its pending work by discarding some continuations.
The new isolated Rust `DepthFirstReplay` stores a board, private-history endpoint,
generated move list and next untried move at each suspended stack frame. It
preserves that stack across deadlines. Appending an observation invalidates old
outputs and returns those leaves to pending work; every published board must
reach the complete current private-history endpoint. Capacity exhaustion raises
an explicit error instead of silently dropping a path.

This is exact continuation retention **relative to the supplied checkpoint**.
Checkpoints remain sampled subsets of the earlier belief. It does not restore
the full information set or create calibrated posterior probabilities. Both
recovery adapters explicitly label their outputs `checkpoint-subset`.

The isolated build adds a class beside the unchanged native implementation.
Preflight V1 caught a zero-time call that incremented a diagnostic counter.
V2 fixes this no-op contract and passes all seven check groups: exact small-state
parity, sliced parity, castling, en passant, promotion, observation append after
partial output, and explicit capacity failure with the parent continuation intact.
V1's failed output and source snapshot remain preserved.

Artifacts:

- [V2 preflight protocol](../benchmarks/plans/macos-misty-dfs-preflight-2026-11-03-v2.json)
- [V2 gate](../results/macos-misty-dfs-preflight-2026-11-03-v2/gate.json)
- [History protocol](../benchmarks/plans/macos-misty-dfs-histories-2026-11-03-v1.json)
- [History results](../results/macos-misty-dfs-histories-2026-11-03-v1/gate.json)
- [Source](../benchmarks/misty_dfs_replay/cursor.rs)

## Matched private-history results

Both recovery arms persist across turns. They share the same evolving main
tracker and archived checkpoints. This comparison tests native retention and
traversal, unlike the preceding restart-versus-persistence study.

Each arm gets at most one second and 20% of the adaptive turn allowance, with
main tracking, checkpoint capture and emergency scoring charged first. A second
for search is charged as a reserve but is **not actually executed**. Own recorded
moves and clocks remain fixed. Main depletion is not injected; changing the
algorithm seed or platform can change when it occurs.

| Private history | Role | Empty-main decisions | Bounded recovery | Strict serial DFS |
| --- | --- | ---: | ---: | ---: |
| 1642106 Black | Known development case | 0 | 0 | 0 |
| 1642107 Black | Known development case | 5 | 0 | 0 |
| 1652106 White | Evaluation | 5 | 0 | 0 |
| 1652107 Black | Evaluation | 0 | 0 | 0 |
| 1652111 Black | Evaluation | 35 | 32 | 2 |
| 1653106 Black | Evaluation | 4 | 0 | 0 |
| 1652101 Black | Evaluation control | 0 | 0 | 0 |
| 1652101 White | Evaluation control | 0 | 0 | 0 |

**The strict-DFS gate failed.** Both methods recovered in only one of the six
evaluation histories; the requirement was at least two. Strict DFS restored
2/44 empty evaluation decisions versus 32/44 for bounded recovery, and did not
sustain three consecutive recovered turns. These decisions are strongly
correlated within a game, not 44 independent trials. All integrity and elapsed
checks passed. Source histories were previously reviewed, so the evaluation is
not a pristine statistical holdout.

### The concrete failure in 1652111 Black

At ply 43, the private observation was unchanged from ply 42, yet the retained
main support had no compatible successor. Hidden movement can eliminate all
retained worlds even without a newly visible piece.

Strict replay reached checkpoint 25 and found 20 current boards at ply 43,
then 32 at ply 45. None of those inspected piece placements matched the referee
position; they were nevertheless consistent with the delivered private history.
At ply 47 the next observation eliminated those outputs. Strict replay continued
exploring checkpoint 25, then checkpoint 21, reaching 122,757,701 transitions at
the latter by ply 111. It never reached checkpoint 13. Across this episode it
used 26.86 seconds of recovery work and restored only two decisions.

The bounded cursor discarded paths and moved down the checkpoint ladder faster.
It reached checkpoint 13 and restored support at ply 49, maintaining support for
32 consecutive decisions through ply 111 using 3.25 seconds in total. This does
not make discarded paths harmless; it shows that exhaustive service of one
checkpoint can starve another useful source of hypotheses.

Post-decision inspection finds the actual piece placement among the sampled
bounded witnesses on 18 of those 32 decisions, including the final single-board
supports. At most 64 witnesses were inspected per output; absence from a sample
is not proof of absence from a larger support. This comparison ignores FEN
counters/rights and cannot certify the real hidden trajectory. Referee truth was
not supplied to either recovery method.

Other first failures were concrete observation constraints: a hidden rook
captured White's bishop on a4 at ply 58 in 1652106 White; a bishop captured Black's
pawn on d5 at ply 59 in 1653106 Black. Both methods failed to recover within the
remaining recorded windows. The fresh development replay of 1642106 Black did
not deplete at all; it was not replaced with a more favorable seed.

## Conservative tactical rule: independent table evaluation

The preceding study's known example had a risky king move and a comparable
zero-modeled-loss alternative that the experimental confidence guard rejected.
The frozen proposed rule permits that conservative substitution on a fully
scanned, completed, certified subset of at most 64 boards. It does not interpret
board frequencies as calibrated probabilities.

The [new protocol](../benchmarks/plans/macos-misty-tactical-independent-2026-11-03-v1.json)
examined every candidate decision from the separate 48-game idle-budget cohort.
Both selectors received the identical saved pre-guard search proposal and risk
table. This isolates final selection; it does not simulate either whole commit
pipeline. All outputs were sealed and hashed before full referee boards entered
a separate one-ply audit.

- 2,208 saved decisions inspected; 647 qualified. The other 1,561 lacked a
  completed retained support of 1–64 boards.
- One changed decision, in 1652112 Black at ply 81: the confidence selector kept
  `Kd4–c5` (1/53 modeled immediate losses); the conservative rule chose `e3–e2`
  (0/53, and better stored search value). Both were immediately safe on the
  actual board. The historical bot had already chosen `e3–e2`.
- Neither selector avoided the two actual immediate king losses in this subset.
  In 1653107 White at ply 6, every action had positive modeled risk; `Bc1–e3`
  was tied for the lowest risk and lost to a hidden queen on a5. In 1653110 White
  at ply 124, `Kh4–g5` had 2/19 modeled losses while every alternative had 19/19;
  the actual hidden king was on f5.
- No introduced immediate losses, but also no measured additional saves.
  The diagnostic gate failed: it required changes in at least two games and at
  least one actual immediate loss avoided, with no new immediate loss.

The [result](../results/macos-misty-tactical-independent-2026-11-03-v1/result.json)
does not invalidate the known-example repair. It does show that broad usefulness
has not been established. Ordinary small retained supports are only a proxy for
recovered subsets. Neither a one-ply improvement nor its absence establishes
game strength. The rule remains uninstalled.

## Next structural test: fair checkpoint service

The serial-DFS trace motivates one change: preserve a separate replay cursor for
each checkpoint and service them in round-robin five-millisecond quanta. A
previously useful checkpoint gets the first quantum next turn, not the whole
allowance. The total per-turn time ceiling stays unchanged. Up to 17 tasks and
32,768 aggregate pending frames are permitted under the same 6 GiB RSS ceiling;
this uses more suspended state than the serial comparator.

Only one current checkpoint support is published. The design does not mix
overlapping checkpoint supports into an unjustified probability distribution.
The [portfolio protocol](../benchmarks/plans/macos-misty-dfs-portfolio-2026-11-03-v1.json)
uses fresh algorithm seeds but the same eight inspected source histories. It is
explicitly a development test, not independent confirmation. Passing would only
justify separately registered validation. The registered stopping rule ends this
study at its gate without seed replacements or threshold tuning.

The portfolio completed all eight histories and failed its development gate:

| Private history | Role retained from prior study | Empty-main decisions | Bounded recovery | Fair DFS portfolio |
| --- | --- | ---: | ---: | ---: |
| 1642106 Black | Development | 11 | 0 | 0 |
| 1642107 Black | Development | 5 | 3 | 3 |
| 1652106 White | Evaluation | 0 | 0 | 0 |
| 1652107 Black | Evaluation | 0 | 0 | 0 |
| 1652111 Black | Evaluation | 0 | 0 | 0 |
| 1653106 Black | Evaluation | 11 | 1 | 0 |
| 1652101 Black | Evaluation control | 0 | 0 | 0 |
| 1652101 White | Evaluation control | 0 | 0 | 0 |

Thus the designated evaluation portion restored zero turns versus one for the
comparator. The three portfolio recoveries were the same plies 41, 43 and 45 in
the known 1642107 Black development history; none of their inspected placements
matched the referee board. That does not make them incompatible with private
history, but it limits their interpretation. Maximum aggregate pending frames
was 6,956, below the registered 32,768 cap. No continuation was dropped by DFS.
All integrity/resource checks passed. No extra seeds or follow-up games launched.

These two recovery batches must not be pooled as if they had identical failure
conditions. Fresh main-tracker seeds altered which beliefs depleted. For example,
1652111 Black had 35 empty decisions in the serial-DFS batch and none in the
portfolio batch. Each *within-batch* comparison still shares exactly one main
tracker between its arms, but across-batch counts cannot isolate the scheduling
change. The portfolio result is neither evidence of a strength gain nor a clean
causal comparison with serial DFS.

## Resource audit and next research decision

Each recovery batch replayed 254 decisions. The serial batch took 137.76 seconds
across its child processes, and the portfolio batch 111.83 seconds. Largest
observed process-tree RSS was 239 MB and 242 MB respectively. Recovery slices
exceeded their nominal caps by at most 0.96 ms, below the registered 80 ms
allowance. The charged-component total stayed below 2.90 seconds per decision.

These totals exclude private-fixture parsing, observation/event preparation and
post-output validation, and reserve rather than execute one second of search.
They therefore **do not validate real full-controller clocks or absence of
forfeits**. Native and input/source hashes were checked again after completion.
See the [serial completion review](../results/macos-misty-dfs-histories-2026-11-03-v1/completion-review.json)
and [portfolio completion review](../results/macos-misty-dfs-portfolio-2026-11-03-v1/completion-review.json).

The tactical replay took 0.70 seconds and peaked at 151 MB observed RSS. It ran
only saved-table selectors and a one-ply post-decision audit, with no new search.
All jobs used the local compute lock and nice 10; no jobs remain running from
these protocols.

The next useful research asset is a frozen **failure fixture**, containing the
exact private event ledger, checkpoint FENs, suspended native work and remaining
clock at naturally occurring depletion. Collect and seal these before choosing
the next recovery candidate. All candidate methods should consume the same
fixture and subsequent private observations. This would remove the need to
rebuild a differently sampled main belief for each experiment and make the
recovery comparison reproducible.

After that, prioritize evidence-directed reconstruction: use already-delivered
capture and visibility constraints to rule out large branches early, or cache
fully disproven suffix subproblems. Any such pruning must be logically sound
under private history, with all-dead claims kept separate from budget expiration.
Ordering hypotheses by likelihood is a different approximation and should have
its own experiment. Neither this mechanism, the necessary cache equivalence,
nor a stronger playing policy has been established by the current results.

The research conclusion is to retain the correctness primitive and reject its
promotion as a recovery improvement. Keep the earlier bounded recovery as a
diagnostic comparator only; 32 recovered turns in one recorded history is not
evidence that it improves tournament strength. No current default or queued
Linux study was altered.
