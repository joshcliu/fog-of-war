# Recovering from the previous searched roots

**Completed: availability gate failed.** This offline diagnostic recovered
witnesses in only one of four eligible depletion transitions, below the required
two distinct histories. Integrity checks passed. No playing controller, running
Linux cohort, frozen artifact or default changed, and no games follow this result.

## Result and interpretation

The [completed gate](../results/macos-misty-last-roots-diagnostic-2026-11-05-v1/gate.json)
and [sealed private inputs](../results/macos-misty-last-roots-diagnostic-2026-11-05-v1/private-seal.json)
cover all 48 declared historical streams: 2,208 decisions and 51 empty decisions.
Only four decisions were eligible first transitions from a nonempty searched
belief. Later turns in an already empty episode are not additional independent
recovery opportunities for this one-turn mechanism.

| Stream / empty ply | Previous own move | Prior retained count / saved roots | Recovered witnesses | Elapsed |
| --- | --- | --- | ---: | ---: |
| 1653106 Black / 45 | Re8–e2 | 225 / 32 | 0 | 3.80 ms |
| 1652106 White / 46 | Ra1–d1 | 4 / 4 | 0 | 0.55 ms |
| 1652107 Black / 49 | Qc6–e4 | 11 / 11 | 0 | 1.09 ms |
| 1652111 Black / 95 | Rg6–g1 | 4 / 4 | 18 | 2.78 ms |

Every enumeration finished within its original 150–250 ms allowance. In the
three failures, **all saved roots were rejected by the post-own-move observation**,
before any opponent replies were examined. More time for this exact traversal
cannot rescue those roots. In two failures the saved roots covered the entire
reported previous retained set (four and eleven boards); in the 225-board case
the unsearched 193 previous boards were unavailable to this diagnostic and no
conclusion is made about them. Previous enumeration could be partial, and all
current failures had a history of truncation. These are not claims that the full
mathematical compatible set was empty.

The successful case examined 50 legal opponent replies and produced 18 distinct
current witnesses. Its prior four roots included two rejected by the own-move
observation. This establishes a real but narrow recovery opportunity, not a
passed availability gate, improved beliefs in general, or stronger play.

Eight movement fixtures covered both colors, castling, en passant and promotion.
Expiry kept an unfinished empty traversal distinct from exhaustive failure;
wrong observations and corrupted legal sets were rejected. Every historical
witness was rechecked against its saved ancestor, own move, both new private
observations and current legal actions. The audit does not reconstruct full
history before those saved roots. No engine search or new game was executed.

The next research question shifts toward preventing poor information/support
conditions earlier, rather than extending this failed retry. A separate passive
measurement of the thesis's information-acquisition cost is a possible next
diagnostic; it would need its own registered cases, integrity and runtime gates.
The failed gate here is retained unchanged, with no extra traces or rerolls.

## What the literature and earlier experiments establish

Obscuro maintains the full observation-compatible position set separately from
its sampled search roots. Replenishing search roots therefore assumes that this
larger source remains available. Our resource-bounded tracker can discard that
support, so the paper's replenishment procedure is not itself a remedy for our
empty retained pool. See [Section 3 and Appendix C.1](https://arxiv.org/html/2506.01242v2)
and the [earlier close reading](obscuro-belief-exhaustion-close-read-2026-10-28.md).

POMCP explicitly discusses particle deprivation and reinvigoration, including
adding noise to particles. In chess, changing a hidden piece location can violate
an earlier observation, so that example needs a domain-specific consistency
mechanism before adoption. This is an applicability limit, not a defect in
POMCP. See [Section 3.2](https://proceedings.neurips.cc/paper_files/paper/2010/file/edfbe1afcf9246bb0d40eb4d8027d90f-Paper.pdf).

The RBC competition report describes checkpoint resimulation when wbernar5 loses
all tracked states. That is a precedent for our existing checkpoint experiments,
not a guarantee of recovery within this project's clock or under FoW's different
observation rules. See [Table 1](https://proceedings.mlr.press/v123/gardner20a/gardner20a.pdf).

Our completed experiments limit the useful next step:

| Existing mechanism | Local result | Implication |
| --- | --- | --- |
| Persistent bounded checkpoint replay | More recoveries than restart, but only one evaluation history recovered; gate failed | Persistence alone is insufficient |
| Strict serial DFS | 2/44 empty evaluation decisions restored versus 32/44 bounded replay | Preserving all continuations can starve useful older checkpoints |
| Fair DFS checkpoint portfolio | Zero evaluation recoveries versus one for its matched bounded control | Fair scheduling did not establish usefulness |
| Necessary reachability pruning | 1/24 restored, equal to strict DFS; bounded replay 7/24 | Millions of safe rejections still did not reach useful witnesses |
| Exact state memoization | All three arms restored 1/24 in its separate matched run | Duplicate-work savings did not resolve the support problem |
| Independent 4,096-state shadow pool | Both registered natural-depletion targets failed | A second smaller pruned pool can exhaust too |

These are different protocols and seeds, not comparable strength estimates.
The 32/44 bounded result and later 1/24 result must not be cherry-picked or pooled.
Detailed limitations are in the [DFS](dfs-recovery-local-research-2026-11-03.md),
[reachability](reachability-recovery-local-research-2026-11-03.md),
[state reuse](state-reuse-recovery-local-research-2026-11-03.md), and
[shadow-pool](misty-resilience-repairs-2026-11-03.md) reports.

## A narrower availability question

At the first empty decision of a depletion episode, the bot may still have the
preceding turn's searched roots. Apply the actual own move to each root, check
the player's observation after that move, enumerate every legal opponent reply,
then check the player's new observation and legal actions. Every surviving
board has a valid two-ply continuation from that saved root.

Formally, for the saved root subset R, actual own move a and delivered observations
o1 and o2, the candidate witness set contains T(T(s,a),b) for s in R and legal
opponent reply b, provided both observation checks and the current legal-action
check pass. No opponent move from the replay is used. No low model probability
can eliminate a legal reply in this diagnostic.

This can help only when bounded main tracking discarded a useful successor or
has not reached it. If the preceding roots already omitted every compatible
history, this method cannot recover one. It also does not prove the earlier
hidden lineage from scratch: it relies on the saved native search-root artifacts.

The [running root-reuse experiment](misty-root-reuse-2026-11-04.md) has a different
scope. It mixes forecast proposals into an already nonempty 32-root search and
does not activate on an empty main belief. This diagnostic tests availability
at depletion, with no forecast weighting and no integration into that candidate.

## Frozen diagnostic specification

- [Protocol](../benchmarks/plans/macos-misty-last-roots-diagnostic-2026-11-05-v1.json).
- [Runner](../benchmarks/misty_last_roots/diagnostic.py).
- Inputs: all 48 completed historical Idle Budget candidate streams, all
  contiguous nonempty-to-empty transitions with 1–32 previous searched roots.
  No win/loss filtering, replacement streams or new algorithm seeds.
- Seal only the player's observations, own action, saved roots and clock/trace
  metadata. The probe receives no full referee board or opponent action.
- Recovery allowance: at most 250 ms and 20% of the historical turn budget,
  additionally limited by the remaining allowance after recorded decision time
  and a one-second search reserve. The probe does not execute that search.
- Validate both colors, castling, en passant, promotion, cancellation, private
  observation rejection and legal-action corruption before historical probes.
- Preserve completed witnesses on interruption; an interrupted empty traversal
  is unknown, never a proof that no continuation exists.
- Gate: clean integrity/resource checks and at least four witnesses in at least
  two distinct historical streams. Passing permits designing held-out validation
  only; no games or feature installation are authorized by this diagnostic.

This is development on already inspected Linux-generated traces, executed on
Mac under the local compute lock. It neither reproduces a whole historical
controller nor measures Linux latency. Parsing and private-history reconstruction
are outside the proposed recovery timer, and future integration must account for
them. Availability is not calibrated belief quality or playing strength.

The complete 24-game Mac root-reuse screen and the separate Linux correctness
cohort retain their original policies, seeds, gates and stopping rules.
