# Monotonic material guard: clean screen, no strength advancement

The isolated correction scored **12.5/24 against frozen Linux Fogitos v5**
(11 wins, 3 draws, 10 losses), below the preregistered 15-point threshold.
There were no forfeits. The descriptive paired bootstrap 95% interval was
33.3–68.8%; this small screen does not distinguish a strength gain from noise.
White scored 9/12 and Black 3.5/12, so the combined balanced-color result matters.
No confirmation, default change or arena upload follows.

The eight preceding 30+0.5 safety games finished at 4/8, with no forfeits.
Four fresh private contexts passed raw-search/default-off parity, and all edge
and corruption-rejection contracts passed. The independent completed-game audit
reconstructed legal moves, private inputs and clocks in all 32 games, verified
84 source pins and 1,182 runtime/input pins, and found no integrity failure.
All production games used the complete guards. Fixed-work parity bypassed the
optional material guards equally in all arms; it is not a claim that timed
parent/off trajectories must be identical.

The Sketch5 job completed at 10:50:49 UTC in 559.73 seconds. It used up to 24
disjoint four-logical-CPU lanes, two startup slots, 8 GiB per game process tree,
and a 64 GiB aggregate limit. The exact supervisor was absent at 10:51:39 UTC.
The first V1 preflight failure remains archived: it required an optional parent
guard to complete despite its deadline. V2 changed qualification methodology and
used fresh contexts/seeds, with no production actor or patch changes.

## What the correction does and does not establish

The earlier component diagnostic corrected all 36 adverse material redirects
across 223 private contexts. The correction requires a material replacement to
have no greater immediate king-risk fraction on the guard's own evaluated
sample. It does not calibrate the sample, improve leaf values, repair the
separate final king guard, or guarantee survival on the actual board.

In the screen, candidate catastrophe pruning changed 14 moves; the independent
king-risk sample measured 11 ties, two decreases and one increase. The increase
was 268/1,000 to 277/1,000 in `screen-95710007-black`, ply 131. This independent
sample differs from the prune sample, so it does not demonstrate a violation of
the same-sample contract. Both moves were actually fatal, with no legal immediate
escape on the referee board. The frozen opponent had 20 prune changes, ten of
which increased independently measured risk. Different on-policy positions and
samples prevent treating these counts as a matched causal comparison.

## Gameplay findings

There were only **3 empty-belief decisions among 1,112 candidate decisions**,
versus 13 among 1,111 opponent decisions. Two candidate losses had any empty
belief, and only one ended with an emergency action. Eight losses therefore
cannot be explained by an empty main belief. Nonempty belief alone does not
establish that the true board or the correct probabilities were retained.

Nine losses had an immediate king threat represented in the saved search roots
at their fatal decision. Nine also ended at least five material points down.
That suggests reviewing earlier deterioration, rather than explaining all
losses by the final king move. Material is a descriptive diagnostic, not the
Fog of War objective; losing material can be a sound sacrifice. Representative
private-perspective examples:

- **Missing tactical scenario plus a later override:** in
  `screen-95710012-black`, ply 13, search and both material checks chose
  `Nc6-e5`. The final independent king guard switched to `Qd8xd4` to avoid one
  king-danger world out of 275. A hidden bishop on e3 then captured the queen.
  None of the 32 search roots permitted that bishop reply. The main snapshot
  was complete and marked exact, but its full contents were not saved here:
  the trace establishes a search-root omission, not absence from all 275 worlds.
  The alternative knight move is not proven to win; the trace exposes a
  disconnect between the broad king-risk check and narrower value estimates.
- **Represented danger, chosen gamble:** in `screen-95710003-black`, ply 147,
  `Kg5xf5` lost to the unseen e6 pawn. The true position was in the search roots;
  two of 32 roots, and two of all 45 independently checked worlds, represented
  king loss. `Kh5` had zero immediate sampled risk but value +0.022, versus
  +0.371 for the selected capture, outside the guard's 0.2 comparability band.
  All guards retained search's choice. This motivates investigating continuation
  values/weights; one realized loss does not prove that the gamble was irrational.
- **Actual exhaustion:** `screen-95710006-black`, ply 31, had no current worlds
  and played emergency `Ra8-a6` despite a visible knight on f6 threatening its
  king on g8. `Kh8` and `g7xf6` were immediate escapes on the referee board.
  This is a concrete remaining emergency-policy failure, not representative of
  the other nine final decisions.
- **Representative wins:** `screen-95710004-black` won with a 14-point material
  lead and no empty-belief decisions on either side. `screen-95710001-white`
  won with a 12-point lead, also without empty belief on either side. Their earlier material
  sacrifices show why simply forbidding material loss is not sufficient.

The material review also records the first three consecutive own observations
at least three pawn units behind, and all two-ply material drops greater than
three units. These thresholds were selected after the screen for description,
not used as admission or strength gates. Referee truth appears only in passive
post-decision analysis; actors received their private observations alone.

## Next research question

Keep the correction as an opt-in checkpoint; do not promote it on this screen.
The next architectural question is how to assess candidate moves consistently
over a broader common set of worlds, including plausible opponent continuations,
instead of overriding narrow search values with disconnected safety checks.
First distinguish root coverage from continuation-value errors on fresh private
histories with an equal-work control. Previous root-count, directed-discovery,
learned-prior and cumulative-likelihood failures must inform that protocol.
No new diagnostic or strength batch is registered or running yet. Consumed
screen seeds and examples are development evidence, never fresh validation.

Evidence:

- [Registered V2 plan](../benchmarks/plans/sketch5-guard-monotonic-games-2026-11-12-v2.json)
- [Independent review](../results/guard-monotonic-games-review-2026-11-12-v2.json)
- [Private gameplay and guard transitions](../results/guard-monotonic-games-analysis-2026-11-12-v2.json)
- [Material trajectories](../results/guard-monotonic-material-review-2026-11-12-v2.json)
- [Complete raw study](../results/sketch5-guard-monotonic-games-2026-11-12-v2)
