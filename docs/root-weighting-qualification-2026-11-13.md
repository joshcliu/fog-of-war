# Fresh qualification for learned root weights

The next experiment tests a different use of the trained belief model: assigning
relative likelihood to complete states already retained by Misty. It does not
generate states or repair missing support. The old generation-model failures
remain failures. The positive 72-game archived diagnostic motivates this test;
it is not reused as its validation set.

Protocol: `benchmarks/plans/sketch5-root-weighting-qualification-2026-11-13-v2.json`.
Runner: `benchmarks/root_weighting/qualification_study.py`.
Intended job/output: `sketch5-root-weighting-qualification-2026-11-13-v2`.
**Current status:** completed cleanly at 19:41 UTC, but the two-model prediction
gate failed. The supervisor is verified absent and the independent closed archive
audit passed. Read [the completed result](root-weighting-results-2026-11-13.md).
No model integration or playing test follows. Dispatch/progress entries below
are historical; do not restart the study.

## Fixed experiment

Both raw models from the closed optimization study are frozen at epoch 24,
seeds 2101132001 and 2101132002. This is a role choice, not selection of the
best diagnostic seed. The raw decoder is simpler than the inventory model and
has a separately verified portable implementation that preserves its original
probabilities. Its ability to generate invalid inventories is irrelevant to
whether it may *score* a supplied valid state; no invalid state is inserted.

For each distinct piece placement, score the player's entire available private
history. Split that placement's learned mass among its represented full-state
variants. Mix half of this distribution with half uniform mass over the original
roots. Keep all roots, hidden rights, order and positive support. Controls are
uniform roots and the same mixture using uniform distinct-placement mass.

1. Run Linux parity/deadline/latency checks on four already-used training
   fixture streams; no fresh prediction data is opened by this step.
2. Collect six short-clock safety games and 72 fresh 180+2 games with the exact
   submitted release against auxiliary recovery, Resolve and Idle Budget,
   24 games each with balanced colors. These are unchanged-release games,
   not a new candidate strength screen. Every loss and failure is retained.
3. Seal the replay, private logs, commands, audit and summary hashes. Only after
   collection closes, score both models on the same saved roots and independently
   reconstruct weights, probability metrics and paired intervals.

Fresh safety seeds start at 2101134001, 2101134101 and 2101134201.
Normal games use twelve consecutive seeds starting at 2101135001, 2101135101
and 2101135201, respectively. Each is played in both colors. Opponent seeds
are the declared seed plus one million. All were checked against existing
protocols before registration. Bootstrap seed is 2101133801; portable-fixture
seed is 2101133701. No fitting or model selection occurs.

Both models must improve all-hidden-square Brier by at least 2% against both
controls, with paired 95% lower bounds above zero. Occupied-square Brier and
actual-placement NLL must not regress. Require at least 24 usable pairs,
1,000 eligible decisions and 300 represented-truth decisions. Use ply 24 onward
with hidden information and at least two distinct placements; average positions
within games, colors within opponent/seed pairs, then pairs equally. Conditional
NLL applies only when the actual placement is already present and cannot certify
missing-support recovery. Models must both pass, not merely average well.

Use up to 24 independent four-logical-CPU game lanes, two concurrent startups,
8 GiB worker and 64 GiB aggregate RSS limits. The source lock is held by one
supervisor; each sequential stage owns the compute slot. No GPU is needed for
this small fixed-model inference workload. Parent wall limit is four hours.
Stop and preserve evidence on integrity, runtime, clock or provenance errors;
never reroll or automatically launch strength games.

## Interface and qualification evidence

The saved official starter README explicitly sends both players their private
observation before every ply, and no terminal observation. The local referee
does the same at `vendor/mit-starter/referee.py:609`. The exporter uses exactly
those nonterminal observations plus the player's own recorded moves; the
packaged adapter queues those observations until its clock starts. Thus the
two observations between ordinary decisions are available online, rather than
extra replay information. Opponent moves, full boards and results are redacted
before feature export; labels are read only after predictions are fixed.

The wrapper's contract passed 28 rejected-admission cases and two owned-child
failure/cleanup cases at 17:34 UTC. It rejects a bad result from either model,
insufficient coverage, missing privacy/execution evidence and nonfinite scores.
The prior compiler already passed duplicate-placement, endpoint/order and
positive-mass checks, plus finite-game comparisons against the packaged Resolve
gadget. The raw portable scorer passed reference parity for both frozen models,
72 atomic interruptions and approximately 21 ms p95 for 256 roots after encoding
on the Mac. Linux remains a separate prerequisite, not assumed equivalent.

Preparation exposed two container/provenance details, both preserved under
`results/root-weighting-preparation-2026-11-13`: old local and remote NPZ fixture
containers have different hashes despite identical array bytes/dtypes/shapes;
the remote artifact identities are pinned separately. V1's upload dry run also
rejected 16 unused inherited local NPZ aliases. V2 removes only those unused
pins and changes output identity. No remote job, model inference, game or seed
was consumed by these preparation failures. V2 upload-policy dry validation
passed for 1,564 files; transfer and the completed run followed as recorded below.

## Integration boundary after a pass

The source-specific conditional plan is
[root-weighting integration design](root-weighting-integration-design-2026-11-13.md).
It distinguishes the current zero carried reach from the separate C.1 fallback
baseline and records the root-history approximation. It is not an implementation
or a registered playing test.

Obscuro's Appendix C.3 allows a fully mixed root distribution in Resolve and
uses an equal mixture of uniform mass and blueprint opponent reach. That gives
a relevant algorithmic interface, but our learned placement likelihood is not
blueprint reach. The paper's construction concerns opponent information sets;
an integration must explicitly audit how our root indexing maps to those sets.
Its result does not certify the learned model, missing-world coverage, approximate
leaf values or the safety of our entire sampled implementation. This remains
an experimental prior, with game performance to be measured separately.
[Primary source: Obscuro, Appendix C.3](https://arxiv.org/html/2506.01242v2#A3.SS3).

A pass permits integration design, not submission. The lower model seed is
fixed in advance for that next step. An optional explicit root-prior input must
reach both the iterative Resolve gadget and its final readout; it must not
masquerade as a carried blueprint strategy or replace its follow/exit decisions.
Effective weights remain prior mass times the gadget's follow probability.
Scoring must be charged to the same turn budget and bound to the current private
endpoint and exact root order. An interrupted score publishes no partial prior.

Before any strength claim, require default-off and explicit-uniform parity,
trained portable/native interface checks, no extra private information, unchanged
legal actions, fresh safety games and a separately registered match comparison.
Sampling, guards, search breadth, time allocation and the frozen submission are
unchanged by this qualification. A positive prediction result can still lose
games by concentrating on the wrong worlds; only playing tests can answer that.

## Verified dispatch

The prior ordered study finished and its closed local audit passed at 19:17 UTC.
The frozen V2 upload then verified 1,564 files. Supervisor 2344255 was launched
once at 19:18:24 UTC and verified live at 19:18:38 in the Linux portable-scorer
stage. No games or prediction gate had completed at that observation. The
receipt is `results/root-weighting-launch-status-20261113-v2.json`; inspect
`scripts/remote_root_weighting_status.py` before any further action. Do not start
a separate collection or analysis job while this all-stage supervisor is live.

At 19:21:42 UTC the same exact supervisor remained live. All six safety games
completed without failures (3/6 points). Two of 72 normal-clock collection games
had completed, both losses against auxiliary recovery, with zero failures.
These are partial unchanged-release outcomes, not results for a learned policy.
The latest receipt is `results/root-weighting-observation-20261113T192142.json`.

## Independent closed-archive audit

The local archive auditor is now registered under
`benchmarks/plans/local-root-weighting-archive-review-2026-11-13-v1.json`, but
must not execute while the study is live. After a clean terminal, exact
supervisor absence and one closed fetch, it reconstructs every replay, clock
and outcome, checks packaged/runtime identities and resource records, and
binds each prediction array to the original logged root, actor perspective,
private visibility and post-decision label. It separately recomputes all root
weights, probability metrics, paired intervals and the unchanged gate.

At 19:26 UTC its contract passed 12 rejected closure cases, 20 gate
counterexamples and 22 corrupted replay/array bindings, using two archived
color fixtures from the earlier diagnostic. It opened no current-study data
and ran no model or game. Evidence:
`results/local-root-weighting-archive-contract-2026-11-13-v1/review.json`.
The real closed-archive audit subsequently passed at 19:42 UTC after verified
closure and one fetch. It confirmed the failed prediction gate; see the completed
results report. The earlier contract did not itself audit unfinished data.
