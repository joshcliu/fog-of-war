# Seed-once repair: early safety observations

At 22:55:57 UTC, worker 2857716 was live in 2404104 Black. Seed-only strength
stood at 5/7 points (4W/2D/1L), zero failures; combined remained pending. The
separate [automatic forcing diagnostic](misty-forcing-proof-development-2026-11-04.md)
failed its fixed 12-game usefulness gate with zero certificates in 182 eligible
decisions. Nothing from that diagnostic enters the running study.

### First strength loss: the old richer emergency policy also loses

Candidate Black 2404101 lost at ply 90. Its four emergencies, at plies 45, 47,
87 and 89, had unfinished empty working support, not completed-impossible
enumeration. Extra idle work recovered one current world at ply 49, after two
earlier empty decisions. At ply 85 it still searched 4,780 retained worlds;
the next two turns were empty again despite roughly 1.8 seconds of extra idle
enumeration each. Capacity truncation and dropped continuations had occurred.
There was no clock forfeit: the final decision began with about 126.6 seconds.

At ply 89, Black's private observation showed White's queen on f7 attacking
Black's king on g8. The emergency `e3-e2` ignored this visible attack. The
existing richer private-emergency function was then replayed, unchanged, on the
same full private prefix and its last twelve recorded own moves. It evaluated
all thirteen legal actions and chose `Kg8xf7` in 0.27 ms. Its output was sealed
before the separate full-board audit.

The post-decision audit found that both actions lose immediately: the original
loses to the visible queen; `Kxf7` loses to a rook on f1 that was hidden from
Black before the move. `Kg8-h8` was the only actual immediate escape. This is
not a claim that Kh8 wins, or that the alternate fallback would reach the same
position after changing earlier moves. It falsifies the specific assumption
that the already-written richer fallback saves this final position.

[Registered unchanged-policy probe](../benchmarks/plans/macos-misty-emergency-known-loss-2026-11-04-v1.json)
and [sealed selection plus post-decision audit](../results/macos-misty-emergency-known-loss-2026-11-04-v1/audit.json).

The older standalone resilience cohort was never launched; do not revive its
stale protocol. Private-emergency scoring was later included in the shield and
captor combinations that each scored 10.5/24, while early scanning alone scored
13.5/24. Those bundled results do not isolate emergency scoring, and this single
loss does not establish a better replacement. Any next fallback hypothesis
must address unseen attack exposure using private information and pass its own
independent gate, rather than claiming a visible-threat check solves the problem.

At 22:31:27 UTC, worker 2857716 remained live in seed strength game 2404102
Black. Three strength games were complete: 2/3 points (2W/0D/1L), zero failures.
The [independent closed-prefix audit](../results/macos-misty-seed-closed-review-2026-11-04-v3/audit.json)
passed the first 10 games, all 21 preflight attempts and 798 decisions. This
covers all eight seed-only safety games and its first balanced strength pair,
not the whole cohort or its third strength game. The preceding V2 audit failed
before reading games because the outer interpreter lacked `chess`; V3 used the
already pinned runtime with unchanged evidence and audit code.

Across the four normal-clock safety games the candidate made two emergency
decisions, both with enumeration unfinished; the parent made none. The candidate
used extra idle enumeration on three turns, recovering one. There were no
finished-empty final turns for either side. Thus the short-clock candidate
advantage in emergency counts did not generalize to this small normal-clock
sample. Different trajectories and four games cannot isolate a causal effect.

The [separate forcing-attack development diagnostic](misty-forcing-proof-development-2026-11-04.md)
now passes 28 contracts, including all 17 replies to the known private-world
`f2-f3` example and an observation-compatible counterexample. It is a
single-action checker, not an automated move finder, independent usefulness
result or playing-strength improvement. No live feature changed.

At 22:22:20 UTC, worker 2857716 remained live. The seed-only strength screen
had one completed win (1/1, zero failures); its return game, 2404101 Black,
was running. This is a partial score against frozen Idle Budget, not the
Linux Adaptive benchmark or evidence of general improvement. Both complete
24-game screens still precede selection.

### Follow-up source review: forcing attacks

The existing `EngineV2._prefer_immediate_royal_capture` shortcut requires a
common king square across sampled roots and a highest-valued action that
captures it immediately. `king_capture_imminent` likewise detects an attack
available to the side to move. Ordinary search can discover longer tactics,
but these shortcuts do not exhaustively certify a forcing attack against
every reply across the full private belief. The earlier Adaptive latent-threat
experiment changed expansion priorities and scored 14/24; it was not such a
proof. The earlier small-support recovery selector used saved one-ply king-risk
tables, not a forcing continuation. Neither is evidence that the proposed
extension will improve strength.

A possible *diagnostic design*, not an implemented or registered candidate:

1. Require an endpoint-matching, completely enumerated belief with no inherited
   truncation or dropped continuations. Read every retained world, not a sampled
   subset. The bounded adapter exposes the endpoint, digest, generation and
   coverage; these must remain unchanged throughout any proof attempt.
2. Initially consider only pawn moves or captures. For each common legal action,
   require survival immediately afterward, then check every legal opponent
   reply in every world. A success requires a terminal win or an immediate
   available king capture after every reply. One escaping reply refutes that
   action. A timed-out scan establishes nothing and leaves the policy unchanged.
3. Draw handling cannot use a referee repetition table. The belief interface
   exports FEN positions, not full repetition histories. Restricting the first
   action to a pawn move or capture makes earlier positions unreachable and
   resets the halfmove clock. Within this short continuation, this avoids
   relying on unknown prior repetition counts. It still needs rule-level tests,
   including en passant, promotions, adjacent kings and terminal precedence.
4. Any later own action must be recoverable from its private observation. A
   different hidden-world continuation cannot silently act as a different
   strategy in the same information set. An available king capture reveals its
   target under the course visibility rules; the implementation must verify
   that fact rather than assume it from full-board search.

The development pawn-attack example motivates this bounded question. Independent
private-history cases, a preregistered activation/integrity gate and a fixed
slice of the existing turn budget would be required before any playing test.
No new solver, policy, deadline, source upload or game launch was made during
this review. The currently running repair study remains frozen.

At 22:15:01 UTC, worker 2857716 was live in the first seed-only strength game,
2404101 White. Seed-only safety finished at 2.5/4 under the short clock and 2/4
under 180+2, with zero failures. The combined arm's safety and screen remain
pending. Safety scores do not satisfy the research advancement rule.

The [bounded royal-threat postmortem](../results/macos-misty-seed-royal-postmortem-2026-11-04-v1/audit.json)
passed on four consecutive late decisions of the candidate Black loss. It
reconstructed the official game and evaluated 2,983 successor positions,
including immediate outcomes, repetition and the 50-move rule. The horizon is
one Black action, one White attack, then every Black reply. It uses full-board
truth strictly for postmortem analysis and supplies no move to a playing bot.

- At ply 71, both the searched Kf6 and guard-selected Kh5 avoid a forced loss
  within this short horizon. This does not establish that the guard caused the
  later loss, or that either move is safe farther ahead.
- At ply 73, every Black action permits a forcing White reply within the
  horizon; one witness is f2-f3. White instead played Bf4-c1 in the actual game.
- That delay gave Black a defensive opportunity at ply 75: Nc4-e3 avoids a
  forced loss within the tested horizon, while the recorded Nc4-d6 permits
  f2-f3 followed by king loss against every reply. This does not prove Ne3 wins
  or even survives a deeper continuation.
- At ply 77, the previously verified immediate king loss is unavoidable.

These observations make earlier tactical continuations a better diagnostic
target than altering the last move. The historical guard calibration remains
relevant: sampled danger is useful but not a calibrated posterior, and a lower
estimate is not ground truth. No threshold or running candidate changed.

One possible future diagnostic is a bounded royal-attack proof across a *small,
complete, untruncated private belief*, publishing a move only after checking
every retained world and opponent reply. The actual winning parent's ply 74
had one retained/root world yet delayed a forcing pawn attack. This motivates
the question, not a tested feature or an admitted experiment. Completeness,
draw rules, deadlines and intact default behavior would need explicit tests;
the proof would not apply to missing or pruned support. Existing royal-capture
and threat-search work must be checked before implementing another version.

The first balanced normal-clock pair finished **1/2 (1W/1L), zero failures**.
Both games ended with White winning, so this pair supplies no evidence of an
overall advantage for the repair. Neither player used emergency decisions in
either game. The candidate Black loss had prior retained-belief truncation,
but its final working belief was nonempty and enumeration had completed.

An [exhaustive terminal-position audit](../results/misty-seed-safety-review-2026-11-04-v1/normal-pair-terminal-audit.json)
replayed the recorded legal moves with the official referee, then tested every
legal Black reply immediately before the final move. There were zero escapes
among 18 actions in the candidate White win and zero among 17 in the candidate
Black loss. This uses referee truth **only after the decisions**. It is not a
policy input, alternate-game simulation or proof that a particular earlier move
would win. It shows that changing only the final action cannot prevent either
immediate king loss; follow-up analysis must examine the buildup.

The first normal-clock safety game, candidate White 2403103, was a clean win
after 80 plies. Both sides searched on every turn: 40 decisions each, no
emergencies, no reported truncation and no idle-recovery activation. Average
decision times were 2.945 seconds for the candidate and 2.750 for the parent.
White's Qb7-g7, supported by Nf5, left Black's king on h8 with no surviving
reply. The parent's completed guard evaluated every legal action as king-losing
in all 39 retained worlds. The terminal move is therefore not evidence of an
unfinished safety check or missing belief at that point.

Earlier, at parent ply 75, Qb6-b7 exposed the queen to Qe4xb7. White's queen was
hidden from Black before that move, and none of Black's 32 recorded search roots
put it on e4. Black had 866 retained worlds and completed enumeration; the full
retained set was not dumped, so the roots alone cannot prove its coverage.
Both material checks completed. This is a useful uncertainty/sampling example,
not proof that the evaluator or guard was incorrectly implemented. No alternative
policy was simulated and no live feature changed.
[Normal-clock private-history and telemetry note](../results/misty-seed-safety-review-2026-11-04-v1/first-normal-game.json).

The later closed prefix contains all four seed-only short-clock safety games:
**2.5/4 (2W/1D/1L), zero failures**. The independent
[closed-prefix audit](../results/macos-misty-seed-closed-review-2026-11-04-v1/audit.json)
passed all 21 preflight attempts and 256 recorded game decisions, including
command identities, both clocks, private-input contracts, scores, resource
records and host admission. It rehashed 110 locally available source pins;
unavailable Linux artifacts remain covered by the worker's runtime checks.
This audit explicitly cannot select a candidate or verify a terminal cohort.

Across these games the candidate made 12 emergency decisions and the parent
35. Every empty decision still had unfinished enumeration. Neither side had
extra idle-recovery slices under these short-clock allowances. Optional guards
were incomplete on 95/128 candidate decisions and 66/128 parent decisions;
these are allowed retained-policy deadline exits, not technical forfeits.
Different trajectories and search availability prevent causal comparisons of
these frequencies.

The candidate's loss, White 2403102, ended at ply 91 after an emergency g2-g3.
At the preceding private observation its bishop had disappeared from b2 after
the opponent's turn, while its king remained h2 and its pawn g2. An enemy's
presence on b2 after that non-pawn capture was inferable, although its type was
hidden. The subsequent referee-only audit identifies that captor as a rook:
moving g2 opened its rank to the king. The earlier
[hidden-captor policy](hidden-captor-local-research-2026-11-03.md) was designed
for this class of failure; this is not a newly invented mechanism. Its prior
Linux cohort failed advancement, and it has not been replayed on this case.
This loss therefore motivates comparison with existing evidence, not an
automatic addition to the current repair or a claim that the old feature wins.

At 21:49:40 UTC, Sketch5 worker 2857716 was live in the third short-clock
safety game. The seed-only arm had completed two games for 1.5 points (one win,
one draw), with zero failures. No normal-clock strength games had completed;
the combined arm had not begun its safety games. This is a partial diagnostic
snapshot, not an advancement result.

The first completed game, candidate White 2403101, ended after 52 plies with
the opposing king capturable. Both clock and protocol audits passed. The
candidate used search for all 26 decisions, averaging 0.465 seconds. The
unchanged parent used seven emergency decisions, averaging 0.389 seconds over
all its decisions.

Those seven emergencies do **not** demonstrate that every compatible history
was eliminated. At each one the parent's current working set was empty while
enumeration remained unfinished. It briefly regained 23 worlds at ply 41.
No truncation or dropped continuations were reported. Its total per-turn
budgets were below one second, while the unchanged idle-recovery policy
reserves a full second for search. Consequently the extra enumeration deadline
had already expired; none of its empty turns received extra idle slices.
This case illustrates a limitation under the safety test's 30+0.2 clock. It
does not measure the same policy under the normal 180+2 clock.

Black's private observations last showed White's bishop on a4 at ply 48.
The bishop disappeared from Black's visibility after White's next move. At
ply 51 Black's emergency policy played f7-f5 with no enemy bishop visible.
White's own observation shows its bishop on b3; the pawn advance exposed the
b3-c4-d5-e6-f7-g8 diagonal and revealed Black's king on g8. This explains the
terminal tactical event without giving the decision policy referee truth.
It does not establish that a historical-threat guard would have won or that
changing the search initializer caused this particular victory.

The repair changes strategy initialization, so its moves can lead to different
belief trajectories. Comparing the two sides of one game cannot isolate a
causal effect on belief coverage. Both full preregistered screens remain
unchanged and must finish before selection. No extra recovery or timing feature
has been added to either arm.

[Hashed replay and telemetry analysis](../results/misty-seed-safety-review-2026-11-04-v1/first-game.json)
and [live worker snapshot](../results/misty-seed-safety-review-2026-11-04-v1/remote-status.json)
preserve this observation. The first-game analysis is descriptive; it is not
the independent terminal audit required for subsequent selection.
