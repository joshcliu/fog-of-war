# What to carry forward from the v11 experiments

**December 1, 2026.** The best-supported v11 builds have scored in the low-to-mid fifties against submitted v10. An initial 61% for RC13 and an exploratory White advantage for RC16 both shrank with more games. A new checkpoint needs fresh evidence for its own package and a concurrent reference against older opponents. Scores below are game points including half a point per draw. Screen, confirmation, tactical replay and observational results answer different questions.

## The numbered builds

| Build | What was tried | What the evidence supports |
|---|---|---|
| RC1 | Belief repair plus a faster clock and a small bonus for unseen king attacks. | About 55% versus v10 in confirmation, with worse transfer than the prior v10 marks. The combination confounded its components. |
| RC2 | Belief repair alone on v10. | 210.5/400 versus v10. Repair restored search in previously lost positions, but triggered in only 19 games of that match. |
| RC3 | Score possible opponent moves with Stockfish before updating the belief. | An experimental worker for mixing board plausibility with the move table. Subsequent candidates activated and tested the change. |
| RC4–6 | RC4 added a deeper check on heavy boards, RC5 a wider candidate scan, RC6 a veto. | Replay move values improved in some settings. The deep check cost game points. These were development workers with optional features. |
| RC7 | Froze engine-informed board weights at their fitted strength. | Better coverage of the true board, about 52% against v10 in a stopped match. Coverage alone didn't deliver the target. |
| RC8–11 | RC8 chose less predictable moves within solver support. RC9 extended this to the opening. RC10 added opening setups and RC11 added fresh-move variants. | Some opponents lost the true board, but the material and development cost offset it. The later hidden-attack confirmation shed the stealth opening. |
| RC12 / RC12c | Stronger engine terms on up to 2,000 parent boards. RC12c includes the explicit castling evaluation fix and ordinary clock. | Packaged RC12 scored 108.5/200 versus v10. Exact RC12c scored 138.5/256 and 404.5/768 on separate panels. In the overnight field it scored 78/128 versus v9 and 95/128 versus v8. |
| RC13 / RC13c | RC12 with 0.3 hidden-king-attack credit, then the castling fix. | Initial 122/200 versus v10. The later review found 56.8% in 600 v10 games across the reported stock settings/runs. The bonus produced more threats against v10, with uneven transfer against v9 and v8. |
| RC14 | Penalize risk created by moving the king or exposing it. | Seven tactical repairs and one regression on selected fixtures. Against v10 the live challenger scored 11.5/24 to RC13’s 14/24, and also trailed versus v9 and v8. |
| RC15 | Review an apparently profitable capture if the whole belief contains an unseen recapture missed by the search sample. | Six switches in 80 starts. One helped and one hurt. Both continuations earned 42/80; full strength screen stayed closed. |
| RC16 | On White only, soften engine terms and shift guaranteed fresh roots to weighted draws. Black keeps RC12c. | On fresh seeds White scored 218/384 to stock’s 215/384. Overall 403.5/768 versus v10, paired 95% interval 49.6–55.5%. Both registered improvement checks failed. |

Sources for the numbered lineage include the [release settings](../release), [early checkpoint and replay audit](../../../../fog-of-war/docs/arena-route-v8-v11-retrospective-2026-11-29.md), [research log](../SESSION_LOG_2026-11-29.md), [December 1 field review](../SESSION_LOG_2026-11-30-review.md), [RC14 field screen](../rc13_followup/king_self/README.md), [RC15 fork results](../rc15_capture_review/README.md), [RC12c factorial](../rc12c_overnight_belief/README.md) and [RC16 final decision](../../../results/arena-route/rc12c-white-belief-confirmation-20261201-v1/decision.json).

## Where the other agent’s plans stand

The November 29 log contains 33 numbered proposals, including research methods. The table maps those original numbers to the resulting evidence. “Proposed” means the records reviewed here did not establish a strength result for that specific implementation.

| Original ideas | Experiment or proposal | Disposition |
|---|---|---|
| 1–3 | Model likely missed attacks, scale credit by material, or use intermediate flat credit. | Quiet-trap modeling improved an offline predictor. Its live arm scored 6.5/24 versus stock’s 10/24 against v10. Material-dependent credit also missed its gate. A general benefit from tuning the flat credit remains unresolved. |
| 4–9, 22 | Count-based king risk, fitted risk, hard risk floor, rescue among losing moves, shelter, scouting before stepping, and self-created risk. | K2 scored 47.5/108 against its parent. RC14’s selected tactical wins failed to convert in the field. Shelter and preparatory vision remain hypotheses. |
| 10–13 | Packaged RC12, online opponent type, opening recognition and threats on dropped boards. | RC12 field results support its use as a control. Opponent recognition and move-history fits had transfer or opportunity limits. A calibrated live risk map for discarded boards has no demonstrated gain. |
| 14–16, 24–25 | Clock allocation, full-belief piece checks, deep vetoes, level-middlegame spending, and solving small beliefs. | T2’s 55% against stock did not transfer. A 2,000-game test of an extra half second found no field gain. Equal-budget full-support verification changed 14 of 48 moves, with two substantial improvements and four regressions on independent grading. RC15 tested the hidden-recapture branch. |
| 17–21 | Leading indicators, varied sparring pool, additional replay sets, arena field performance, scouting strong teams. | Produced top-team, private-belief, hidden-attack and walk-in evidence. Opportunity counts and replay correctness are diagnostics. Arena and family-specific matchups require separate attribution. |
| 23 | Mix the solver’s strategic opponent with a policy learned from historical play. | A forecast-only probe improved over uniform smoothing but was indistinguishable from native search. RC17 now tests the policy **inside** the search on the repaired base. |
| 26–27 | Losing-position strategy and learning residual fog-specific values. | Conditional hidden-attack credit and quiet-value models were tested. No confirmed gain for an overall losing-position policy or learned value replacement. |
| 28–33 | Calibrate a faster screen, ponder on the opponent clock, recognize opponents by speed, learn recurring finishes, last-resort draw strategy, take with the cheaper piece. | Timing and replay audits exist. Cheaper recapture and repetition rules did not earn release gates. The fast-screen calibration and opponent-clock pondering were proposals. RC17 uses the actual match clock. |

The clock plan covers belief/setup/refinement accounting, T2/T3 time shifts, load-related throughput, slider and ray lookup acceleration, charging work to the increment, sampler accounting, the all-turn half-second panel, and the deferred solver-wait study. Other follow-ups cover hidden exits and double attacks, incoming attacks and earlier escape, alternative defender histories, opponent move memory and fixed-depth reply likelihoods, lost material and unsafe overrides, repetition and promotions, second-visit penalties, outcome-based move choice and solver reuse. The castling evaluation fault was reproduced and repaired; one historical infrastructure or trace failure is never counted as a strength gain. [Clock research brief](../CLOCK_RESEARCH_PLAN.md) · [Clock measurements and final comparisons](../rc13_followup/clock/README.md) · [Follow-up evidence ledger](../rc13_followup/README.md) · [Other agent’s plans and final review](../SESSION_LOG_2026-11-30-review.md)

### The December 1 proposals

Across 1,200 games of v11 variants against v10, the other agent found that 281 of 292 games with a three-point material lead sustained for ten plies ended in a win. In its separate 800-game exchange survey, an unseen recapture contributed the largest identified share of material losses. In the larger survey, threefold repetition accounted for 318 of 323 draws. These retrospective labels are useful for finding forks. The results of choosing the other move still require actual continuations. [Material and exchange survey](../SESSION_LOG_2026-11-30-review.md#how-games-against-v10-are-decided-and-ideas-for-the-next-candidate-2026-12-01)

| Proposal | Where it stands |
|---|---|
| Re-evaluate a contested square across the entire belief | RC15 tested a narrower version on unseen recaptures, with a net zero gain in the 80 forks. Quiet moves onto contested squares remain a distinct hypothesis. |
| Vary willingness to repeat according to material | A material-stratified draw rate gives a reason to measure this. It leaves open whether a safe, winning alternative exists at the instant of repetition. |
| Fit the engine weighting to the opponent during play | RC16 used a fixed change to White’s weights. The original proposal would update weights using likelihoods of subsequent private observations. It still needs held-out calibration. |
| Use RC12’s settings as a general-purpose base | RC12c supplies the castling repair, ordinary clock and contemporaneous control for RC17. |

The other agent also identified v10-specific move fitting and unusual openings that exhaust v10’s belief as paths to a high head-to-head score. Given v10’s occasional exhaustion and the availability of belief repair in other builds, either path needs special scrutiny against v9 and v8. The December 1 log’s estimates for combining features are hypotheses, not observed gains.

## Why try RC17

The earlier studies generally changed which boards were sampled, what a leaf was worth, or whether the final move was overridden. RC17 changes the *opponent response distribution* used to evaluate moves during solver updates, expansion and carry. This can affect ordinary exchanges and quiet threats on either color. There is no switch limited to a rare final mistake. The strongest counterargument is that the modeled opponent can miss defenses real v10 finds, or the wider response support can consume solver iterations without improving decisions. Count those costs in ordinary games. If RC17 misses its locked gate, compare its matched losses and draws before considering a different architecture. [Candidate protocol](protocol.json)

An earlier reconstruction also used a private-view move model. It reweighted newly drawn root boards using the last hidden move. It scored 26/50 against its parent and 26.5/50 against submitted v5, including three opponent forfeits in the latter result. It missed its advancement rule. This is a concrete caution about confusing a better probability estimate with a better action. RC17 applies its model to *future opponent replies* inside search. [Earlier match results and action-level audit](../../../../fog-of-war/docs/rc1-last-hidden-reply.md)

The RC17 synthetic test also exposed a separate question about the existing regret solver. In the constructed game, starting a solver pass on the optimal pure reply left it with zero positive regret and it reverted to a uniform reply for one update. Before changing that behavior, count how often real search reaches this case with meaningfully different action values, and whether the policy still oscillates near the final decision. That observation would motivate a separate comparison retaining the previous policy on zero positive regret. A rare or quickly resolved event would argue against spending a match panel on it.

## What happened in games

RC17 scored 75/200 against frozen v10 and stock RC12c scored 113.5/200 on the same seed and color assignments. The opening-paired difference was −19.25 percentage points with a 95% interval from −27.0 to −11.5. Both packages completed their games without forfeits. RC17 scored 46/100 as White and 29/100 as Black. Stock scored 58.5 and 55 respectively. The screen stopped the study before confirmation. [Official decision](../../../results/arena-route/rc17-private-reply-20261201-v2/screen/decision.json)

Matched private-history comparisons found two effects. The reply model performed fewer strategy updates under the same wall clock. It also changed decisions at equal update counts. Simply specifying the first Black move would leave much of the observed deficit: when both opened …d5, RC17 earned 15/54 and stock 28.5/54. These opening subgroups are descriptive. [First divergences and fixed-work cases](postmortem/README.md)

The follow-up candidate returns to stock RC12c and directs some ordinary search expansions to unseen captures of a piece that has just made a quiet move. A separate trace audit found no final uniform-regret reset that could have saved any of 768 stock games. [RC18 candidate and experimental design](../rc18_quiet_frontier/README.md) · [Commit-time solver audit](../rc18_solver_probe/README.md)

The carry audit also found an opportunity on ordinary midgame turns. In 5 of 12 representative private histories, the engine recreated at least one selected board after throwing away its last expanded copy. This affected 63 of 294 selected boards with a previously expanded copy. The feasibility build reuses the legal successors and fog observations on that exact board, and recomputes values and repetition status on the new history. Its next test charges it for both recording and reusing the work. [Matched private histories and original tree sizes](../../../results/arena-route/rc18-carry-selection-audit-20261201-v1/README.md) · [Prototype and parity requirements](../rc19_carry_reuse/README.md)

The same cap can also change the search's relative board probabilities. RC12c splits a board's selected weight across all its carried histories before applying the cap. Partial eviction can leave a small fraction of that weight across the survivors, whereas full eviction and reinsertion restores the full weight. Seven of 12 representative private midgame replays experienced partial eviction. Conserving the selected weight would redistribute a median 3.01% of the final normalized group prior on those seven turns. RC20 tests this correction independently, using identical roots at the point where the two versions separate. [Incidence and effect on the actual prior](../../../results/arena-route/rc18-carry-mass-audit-20261201-v1/decision.json) · [Held-out RC20 comparison](../rc20_mass_conservation/protocol.json)

On the held-out 16 private midgame decisions, RC20 changed three moves per color while keeping the same root roster and 138 solver updates. The largest discrepancy between the predicted corrected group prior and the actual patched prior was below 7 × 10⁻¹⁸. The strength study compares RC20 and stock RC12c on fresh matched games against submitted v10. [Held-out decisions](../../../results/arena-route/rc20-mass-conservation-private-20261201-v1/decision.json) · [Strength protocol](../rc20_mass_matches/protocol.json)

## Protocol index

These are the source plans for the follow-up studies. A registered plan is not evidence that games were played. The linked review and study decisions above identify completed, stopped and deferred work.

- [rc13-capture-choice-20261129-v1](../rc13_followup/capture_choice/protocol.json)
- [rc13-castling-incident-transcript-20261130-v1](../rc13_followup/castling_leaf/incident-protocol.json)
- [rc13-castling-leaf-repair-20261130-v1](../rc13_followup/castling_leaf/protocol.json)
- [rc13-clock-affordability-20261130-v1](../rc13_followup/clock/affordability-protocol.json)
- [rc13-clock-affordable-worker-20261130-v1](../rc13_followup/clock/affordable_worker/protocol.json)
- [rc13-all-turn-clock-20261130-v1](../rc13_followup/clock/all_turn/protocol.json)
- [rc13-bulk-visibility-field-20261130-v1](../rc13_followup/clock/bulk_visibility/field/protocol.json)
- [rc13-bulk-visibility-20261130-v1](../rc13_followup/clock/bulk_visibility/protocol.json)
- [rc13 followup / clock / capacity-clock-protocol.json](../rc13_followup/clock/capacity-clock-protocol.json)
- [rc13 followup / clock / engine-skip-protocol.json](../rc13_followup/clock/engine-skip-protocol.json)
- [rc13-clock-equal-spend-20261130-v1](../rc13_followup/clock/equal-spend-protocol.json)
- [rc13-t2-matched-controls-20261130-v2](../rc13_followup/clock/matched_controls/protocol.json)
- [rc13-clock-defender-history-support-20261130-v1](../rc13_followup/clock/offpath-protocol.json)
- [rc13 followup / clock / opening-divergence-protocol.json](../rc13_followup/clock/opening-divergence-protocol.json)
- [rc13 followup / clock / protocol.json](../rc13_followup/clock/protocol.json)
- [rc13 followup / clock / ray lookup / break-even-protocol.json](../rc13_followup/clock/ray_lookup/break-even-protocol.json)
- [rc13-clock-ray-lookup-20261130-v1](../rc13_followup/clock/ray_lookup/protocol.json)
- [rc13-clock-rays-production-20261130-v1](../rc13_followup/clock/ray_production/protocol.json)
- [rc13-clock-recurring-cost-20261130-v1](../rc13_followup/clock/recurring-cost-protocol.json)
- [rc13 followup / clock / retained-work-protocol.json](../rc13_followup/clock/retained-work-protocol.json)
- [rc13-spend-on-recognized-risk-20261130-v1](../rc13_followup/clock/risk-spend-protocol.json)
- [rc13-risk-material-context-20261130-v1](../rc13_followup/clock/risk_forks/material-context-protocol.json)
- [rc13-clock-risk-live-forks-20261130-v1](../rc13_followup/clock/risk_forks/protocol.json)
- [rc13 followup / clock / sampler charge / protocol.json](../rc13_followup/clock/sampler_charge/protocol.json)
- [rc13 followup / clock / search-disagreement-protocol.json](../rc13_followup/clock/search-disagreement-protocol.json)
- [rc13 followup / clock / search-work-protocol.json](../rc13_followup/clock/search-work-protocol.json)
- [rc13-clock-solver-share-20261130-v1](../rc13_followup/clock/solver_share/protocol.json)
- [rc13-clock-suffix-reserve-20261130-v1](../rc13_followup/clock/suffix-reserve-protocol.json)
- [rc13-t2-repaired-field-20261130-v2](../rc13_followup/clock/t2_transfer/protocol-v2.json)
- [rc13-t2-repaired-field-20261130-v3](../rc13_followup/clock/t2_transfer/protocol-v3.json)
- [rc13-t2-repaired-field-20261130-v1](../rc13_followup/clock/t2_transfer/protocol.json)
- [rc13-clock-validation-20261130-v1](../rc13_followup/clock/validation/protocol.json)
- [rc13-complete-support-tactical-verification-20261130-v1](../rc13_followup/complete_support/protocol.json)
- [rc13-defender-alternative-histories-20261130-v1](../rc13_followup/defender_alternatives/protocol.json)
- [rc13-earlier-defense-20261130-v1](../rc13_followup/earlier_defense/protocol.json)
- [rc13-hidden-double-attack-20261130-v1](../rc13_followup/forcing_attack/protocol.json)
- [rc13-forcing-setup-20261130-v1](../rc13_followup/forcing_setup/protocol.json)
- [rc13-hidden-choice-20261130-v1](../rc13_followup/hidden_choice/protocol.json)
- [rc13-hidden-recapture-20261130-v1](../rc13_followup/hidden_recapture/protocol.json)
- [rc13-incoming-attack-20261130-v1](../rc13_followup/incoming_attack/protocol.json)
- [rc13-risk-override-forks-20261129-v2](../rc13_followup/king_correction/fork_protocol.json)
- [rc13 followup / king correction / protocol.json](../rc13_followup/king_correction/protocol.json)
- [rc13-value-risk-consistency-20261130-v1](../rc13_followup/king_correction/value-risk-protocol.json)
- [rc13 followup / king self / exchange-protocol.json](../rc13_followup/king_self/exchange-protocol.json)
- [rc14-self-risk-field-20261130-v2](../rc13_followup/king_self/protocol.json)
- [rc13 followup / leaf value / protocol.json](../rc13_followup/leaf_value/protocol.json)
- [rc13-material-concession-20261130-v1](../rc13_followup/material_concession/protocol.json)
- [rc13-defender-memory-hazard-v1](../rc13_followup/memory-protocol.json)
- [rc13-private-reply-hazard-v1](../rc13_followup/miss-protocol.json)
- [rc13-opponent-move-memory-20261130-v1](../rc13_followup/move_memory/protocol.json)
- [rc13-opening-returns-20261130-v1](../rc13_followup/opening_returns/protocol.json)
- [rc13-opponent-style-20261129-v1](../rc13_followup/opponent_style/protocol.json)
- [rc13-outcome-choice-forks-20261130-v1](../rc13_followup/outcome_choice/forks/protocol.json)
- [rc13-outcome-choice-20261130-v1](../rc13_followup/outcome_choice/protocol.json)
- [rc13-overnight-attack-clock-20261130-v1](../rc13_followup/overnight_attack_clock/protocol.json)
- [rc13-private-escape-20261130-v1](../rc13_followup/private_escape/protocol.json)
- [rc13-private-king-risk-20261130-v1](../rc13_followup/private_king_risk/protocol.json)
- [rc13 followup / promotion / protocol.json](../rc13_followup/promotion/protocol.json)
- [rc12-private-field-20261129-v1](../rc13_followup/rc12-protocol.json)
- [rc13-repetition-anchor-feasibility-20261130-v1](../rc13_followup/repeats/anchor-protocol.json)
- [rc13 followup / repeats / conversion-protocol.json](../rc13_followup/repeats/conversion-protocol.json)
- [rc13-search-backed-cycle-exit-20261130-v1](../rc13_followup/repeats/exit-protocol.json)
- [rc13 followup / repeats / private-shuttle-protocol.json](../rc13_followup/repeats/private-shuttle-protocol.json)
- [rc13 followup / repeats / protocol.json](../rc13_followup/repeats/protocol.json)
- [rc13 followup / repeats / successor-protocol.json](../rc13_followup/repeats/successor-protocol.json)
- [rc13-repetition-trail-window-20261130-v1](../rc13_followup/repeats/trail-window-protocol.json)
- [rc13 followup / repeats / witness-protocol.json](../rc13_followup/repeats/witness-protocol.json)
- [rc13-reply-likelihood-20261130-v1](../rc13_followup/reply_likelihood/protocol.json)
- [rc13-private-reply-forecast-20261129-v1](../rc13_followup/reply_policy/protocol.json)
- [rc13-early-cycle-hazard-20261130-v1](../rc13_followup/second_visit/early-cycle-protocol.json)
- [rc13-second-visit-20261130-v1](../rc13_followup/second_visit/protocol.json)
- [rc13-solver-pass-field-20261130-v1](../rc13_followup/solver_pass/field/protocol.json)
- [rc13-solver-pass-20261130-v1](../rc13_followup/solver_pass/protocol.json)
- [rc13-terminal-escape-horizon-20261130-v1](../rc13_followup/terminal_escape/protocol.json)
- [rc13-private-trap-price-20261129-v1](../rc13_followup/trap-protocol.json)
- [rc13-v9-400-20261130-v2](../rc13_followup/v9_confirmation/protocol-v2.json)
- [rc13-v9-400-20261130-v1](../rc13_followup/v9_confirmation/protocol.json)
