# Where a hidden reply can disappear

The first balanced pair of the private-castling screen contains a useful win
and loss, both without emergency decisions. They expose uncertainty in the
search samples, but the saved evidence does not identify the full cause.
This is a source and replay review, not a new experiment or a strength claim.

In the White win, the parent accepted a knight with its queen. The hidden queen
recapture was represented in only one of its 32 logged search roots. In the
Black loss, the candidate moved a rook to f3 and lost it to a hidden rook on f1.
None of its 32 logged roots contained that particular unobstructed reply.
Both optional checks completed on the latter move. The underlying retained
support contained 11,900 worlds; those worlds were not saved in full.

Evidence: [first win](../results/misty-private-castling-analysis-2026-11-04/first-closed-game.json)
and [opposite-color loss](../results/misty-private-castling-analysis-2026-11-04/first-pair-loss.json).
These are post-decision labels from the referee. No actual hidden piece was
provided to a player's decision process, and no alternative continuation was
simulated.

## What the implementation and logs establish

`LedgerEnumerator.sample_root_fens` draws distinct indices uniformly from the
published current support. The native enumerator separately caps both pending
continuations and current output at 262,144. It retains entries by a seeded
state-hash rank. Its service order alternates mostly recent endpoints with
periodic oldest-work service; it is not a uniform sample over all possible
histories. Once work is dropped, finishing the retained queue does not establish
exhaustive coverage of the original game's compatible histories.

The decision record saves the support count, completion/truncation flags,
transition counters, generation and private-history digest. It saves the search
root FENs, but not every retained FEN. The separate king-risk and optional guard
samples are not fully logged either. A history digest establishes which private
events were supplied; it is not a hash or backup of the retained state set.

Consequently, the following explanations remain distinct:

| Possible cause | What these two replays establish |
| --- | --- |
| Relevant worlds were lost from retained support | Unknown: full support was not captured. |
| Relevant worlds remained but search sampling missed them | Possible; a sample miss alone cannot establish retention. |
| Search represented the threat but underweighted its consequences | Possible in the queen example, where one root represented the reply. |
| A guard missed or accepted the threat | Unknown: completion records do not expose its full sampled worlds or every evaluated continuation. |
| A guard expired before checking | Not the explanation for the rook move: both optional checks completed. |

The candidate's final king move in the loss also had the lowest sampled immediate
king-capture count and highest recorded value among its five legal moves. Merely
choosing the lowest-risk move in that table would not alter this ending. This
does not establish that another move was safe or that the earlier game was lost.

## Why another weighting tweak is premature

The [action-disagreement study](action-disagreement-sampling-2026-11-03.md)
found lower scalar sampling error with plain stratification, but adding extra
disagreement weighting failed the requirement to improve it by at least 2%.
The corrected [equal-size sampler](balanced-root-sampling-2026-11-03.md) then
failed its fresh utility gate: three cases improved, below the required five.
Large proposal pools repeatedly hit the scoring deadline. Those negative results
remain failed; this replay review does not reopen them.

The [likelihood advisory](likelihood-shadow-2026-11-04.md) similarly omitted the
actual successor from eight of 28 sampled forecasts. That study used samples
from larger retained supports. It therefore also cannot tell us how often a
likelihood rule was operating on the wrong retained support rather than merely
a small proposal sample. Reweighting cannot restore a world absent from its input.

## Next diagnostic question

Before another sampling feature, a separate passive diagnostic should capture
the complete retained support and the exact search/guard samples at a small,
predeclared set of private endpoints. It should seal the decision and these
snapshots before opening referee labels or the opponent's next action. This
would allow post-decision attribution of observed tactical replies to retention,
root sampling, guard sampling, or decision valuation.

The collector must use no additional RNG draws or enumerator advancement.
Because copying a large support costs time, collection belongs in a separately
budgeted diagnostic, with telemetry measured explicitly and no strength claim.
Replaying an old history under different deadlines is not a reconstruction of
the original retained support and must not be labeled as one. Missing endpoints,
timeouts and unsupported comparisons must remain in the result.

This is a proposed measurement, not a registered or launched study. The current
Linux timing cohort and Mac solver screen continue unchanged. Their complete
results and independent audits take priority; no policy, sampling weight, default
or source upload changed during this review.
