# What opponent modeling has and has not established

This retrospective checks the completed raw reviews while action-value corpus
V2 runs. It reads no outcomes from that fresh corpus and registers no new model,
experiment or validation set. The source hashes and derived counts are saved in
`results/opponent-modeling-evidence-map-2026-11-12.json`.

| Component | What was measured | Result | What remains unproved |
| --- | --- | --- | --- |
| Learned historical opponent-action predictor | Two frozen seeds, 5,321 held-out decisions each | Both prediction gates passed; batch-256 CPU p95 was 164.28/139.61 ms against 50 ms required | It never reached the private-observation transfer test or playing integration |
| One-step native heuristic advisory | Changed weights among compatible successor boards, then 364 prepared searches on 91 positions | Median change in conditional weights was small (total variation 0.03668); only 1/91 positions changed moves in both replicates | No demonstrated decision or strength improvement |
| Persistent native heuristic history | 252 chronological forecasts | Available on 177 (70.24%); log-loss gain over one-step weighting was 0.287%, below its gate | Persistence did not repair inadequate availability or establish useful inference |
| Public learned action proposals for search | Two complete normal-clock screens | 11.5/24 against uniform proposals; 13.5/24 against frozen v5; zero forfeits | Prediction gains and changed exploration did not establish stronger play |

These are different interventions. The first learned model's failure was a speed
gate, not a completed negative test of learned board-likelihood weighting. The
heuristic advisories were untrained. The public proposal model guided search
exploration rather than maintaining a cumulative posterior over hidden history.
Their measurements cannot be pooled into one claim about opponent modeling.

Predicting the next visible effect can also be easier than distinguishing the
remaining hidden boards. An obvious capture may get a higher predicted probability
while leaving nearly uniform weights among the boards compatible with that capture.
The one-step study directly measured this distinction; better observation scores
alone were insufficient justification for paying its computation cost in play.

This supports keeping the current action-value question separate: can an
action-conditioned model predict which searched alternative has better subsequent
outcomes? Its specification stays frozen and its answer is still unknown. If
opponent modeling is revisited later, it needs a genuinely new implementation or
mechanism, fresh validation and evidence for both inference usefulness and complete
runtime cost. Do not relabel the old consumed histories as new held-out data or
silently retry a failed threshold.

## Support loss is different from an empty belief

The additional closed-report check is recorded in
`results/belief-support-evidence-map-2026-11-12.json`. Among 197 historical
logged belief samples, 39 omitted the actual piece arrangement. Only one of
those 39 logged the whole retained population: four worlds at Black's ply 35
in `game-84210001-white`, all wrong, with no fallback. The other 38 incomplete
samples do not establish loss from the full retained belief. That final actual
position also had no immediate safe move, so this example does not prove that
support loss caused the defeat or identify when the truth was first discarded.

Conversely, all 22 full parent snapshots in the separate stateful-continuation
pilot contained the actual arrangement. Its missed multi-move opportunities
therefore do not require complete support loss as an explanation. In the
monotonic-guard screen, eight of ten losses had no empty-belief decisions, but
that study did not save full support throughout play. Low fallback counts cannot
establish calibrated or correct support in those games.

Keep four diagnostic categories separate: empty belief, actual arrangement
absent from retained support, relevant threat omitted from searched roots, and
represented danger chosen by the final decision process. Existing corpus-V2
parent audits already record full-support placement coverage. Interpret those
records after frozen evaluation; do not use them to alter the current learner,
gate or held-out selection. This retrospective adds no new experiment or model.
