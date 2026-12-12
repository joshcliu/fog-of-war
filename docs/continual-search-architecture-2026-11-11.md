# Direction change: a continual-search engine

The user asked for fundamental architectural changes rather than another layer
of small guards. The exact-belief king override is therefore deferred before
implementation. The goal remains top-five arena strength, not passing a narrow
diagnostic. Historical bots and failed experiments stay frozen as benchmarks.

The new primary track is a **continual imperfect-information search engine**:
retain useful analysis between decisions, represent what each player knows,
and solve the newly conditioned game with fresh optimization state and an
explicit prior strategy. Keep the reliable protocol, chess rules and Stockfish
integration as infrastructure, while replacing search ownership and state flow.

## Why this is an architectural change

Our tested route rebuilds its small sampled search every turn. The existing
root-reuse experiment transported a few positions; it did not retain complete
subtrees, information-set relationships or a usable strategy blueprint, and
finished 9.5/24. The compact blueprint experiment suffered almost no overlap
with freshly sampled next-turn roots. Those failures motivate a coherent stateful
design, not re-enabling the same flags or assuming more roots must help.

Obscuro explicitly carries search structure and a prior strategy across moves,
and uses that strategy in its resolving construction. Its reported average tree
was about 1.07 million nodes, including about 181 thousand carried nodes. Our
controller's 8,192-node cap is much smaller. The paper's five-second AI search
budget excludes enumeration, so this is a structural comparison, not equal-hardware
evidence. [Obscuro, sections 3 and C.1, appendix D](https://arxiv.org/html/2506.01242v2).

Misty's author reports that its earlier carryover copied regrets across changed
subgames and was removed after regression. That is a warning to separate stored
analysis from solver state. [Misty issue 11](https://github.com/brianhliou/misty/issues/11).
Also, the correction on issue 6 attributes the paper's traversal savings to
partial pruning, not simply applying the expansion scope to every CFR update.
[Issue 6 correction](https://github.com/brianhliou/misty/issues/6#issuecomment-5902169895).

## Components of the intended engine

1. **Persistent search and knowledge.** Maintain immutable completed search
   snapshots, stable private-history information identities, and bounded storage.
   New observations condition current roots. Relevant counterfactual branches
   can survive when the opponent cannot distinguish them. Never merge states
   solely because their piece placements or FEN strings match.
2. **Explicit resolving state.** Treat the previous completed strategy as a
   blueprint. Create fresh regrets for a newly constructed subgame, and compute
   the required opponent counterfactual values under a declared convention.
   Reach gifts and Resolve/Maxmargin switching are subsequent coherent parts of
   that solver, not assumed safe because flags exist. Unknown blueprint coverage
   must remain visible. A saved scalar value is insufficient.
3. **A scalable native execution path.** Once semantic correctness is established,
   avoid repeatedly serializing the tree through Python, separate immutable
   solved snapshots from expansion writes, and measure where pruning or parallel
   expansion buys useful depth. Grow trees only with demonstrated end-to-end
   throughput; our prior allocation and pruning probes did not justify expansion
   of their isolated implementations.

Learned evaluation/search guidance is a second architectural option, not added
to this first comparison. A useful future training route would start from strong
search-generated targets and then improve through self-play. Our neural pilot's
0/24 against historical Misty does not support replacing search with that actor.
The learned move prior's prediction improvement also does not yet justify use
as a leaf value or safety blueprint, and its CPU latency gate failed.

## First implemented foundation

`research/continual_search/forest.py` implements immutable tree/blueprint
snapshots and a knowledge-distance rebase. It preserves nodes belonging to
selected boundary subtrees and nearby subtrees connected through shared
descendant information sets. Previous policy probabilities remain separate from
new regret, last-regret and strategy-sum tables, which start at zero. The
primitive also checks a necessary within-search perfect-recall condition.

This interface does **not yet** reconstruct private history, condition on the
next actual observation, attach newly sampled roots, compute counterfactual
alternate values/gifts, run a native continuation, or choose a move. Preserving
an upstream information ID cannot restore information already omitted upstream.
The blueprint is not claimed to be a full-game equilibrium or to make the
partially constructed resolver safe. No game strength follows from this module.

The first registered Sketch5 study audits all eight existing private search
graphs from the partial-refinement diagnostic. It compares rebases to an
independent graph reference, checks that input snapshots stay unchanged and new
regrets are empty, and records retained structure and recall collisions. Up to
eight owned CPU lanes run concurrently; these are structural analyses, not
parallel timed games. Source/input hashes are frozen. No true boards, outcomes,
new model predictions or extra bot decisions enter the selection of contexts.

Protocol: `benchmarks/plans/sketch5-continual-search-foundation-2026-11-11-v1.json`.
Passing it permits continued architecture development, not a 24-game strength
screen. The next substantive milestone is a real controller that carries a
completed graph through actual private observations and compares its next solve
with a cold solve. That must demonstrate useful retained analysis and valid
information sets before full games and population stress tests.

## Completed foundation result

The registered Sketch5 job completed at 18:44 UTC on November 11. All eight
private trees and 24 selected rebases passed their structural checks. The trees
contained 40,668 nodes in total; each rebase retained 31–2,971 nodes, including
1–52 expanded nodes. Four rebases added roots outside the selected information
set through the knowledge graph (422, 24, 466 and 166 roots respectively).
No within-search recall collisions were found. This does not check histories
before the original search roots, or prove that every upstream information
identity is correct.

Eight CPU lanes ran concurrently, using 16 physical cores and their SMT siblings;
no GPU was needed. All processes exited successfully. The artifact review checked
25 pinned source/input hashes before and after, matched the gate to all raw case
records, and found no changes or missing cases. The review is an artifact audit,
not a second execution of the test.

Evidence: `results/sketch5-continual-search-foundation-2026-11-11-v1/gate.json`
and `results/continual-search-foundation-review-2026-11-11-v1.json`.
The result qualifies the primitive only. No new observation was consumed and
no move was selected by it; it has no strength score.

## The decisive comparison to build next

The next implementation should connect this structure to consecutive real
private observations. At each new decision it must account for the actual own
move, condition compatible current histories on the received observation, keep
the separately identified counterfactual histories needed for resolving, and
handle uncovered current worlds explicitly. Retained nodes need valid game
states and history identities in the native engine, not just imported values.

Compare continual search against a cold search using the same current roots,
leaf evaluator and total turn budget; charge conditioning, transfer and solving
to that budget. Record retained useful expansions, new work, blueprint coverage,
memory and deadline completion. Then compare unchanged candidates in fresh games
against the frozen parent and historical opponent population. Neither faster
tree transport nor closer paper reproduction alone establishes stronger play.

The main hypothesis is that analysis accumulated across decisions can support
deeper and more coherent plans than rebuilding a shallow sampled game each turn.
The major risks are wrong information-set conditioning, biased root coverage,
stale alternate values and a growing tree that consumes all solving time. These
are part of the architecture comparison, not reasons to revive the old regret-
carry implementation. Learned guidance remains a later independent track.

## Native continuation implementation and source clarification

The next implementation adds `fork_continual` in a separately compiled native
engine. It compacts complete retained subtrees while preserving packed game
states and both players' running history identities. The old strategy is
exported separately; regrets, visits, last strategies and value moments start
fresh. The original engine is unchanged. It refuses duplicate/overlapping roots,
non-native nodes and path-dependent information costs, which are not yet rebased.

`research/continual_search/conditioning.py` filters those hypotheses by the
recorded own move, the private view immediately after it and the next opponent
turn's private view. It preserves separate history occurrences with identical
boards. The registered diagnostic searches before exposing either future view,
then forces the recorded action for a retrospective transition check. It is not
an on-policy game or an equal-budget strength test. Missing expanded support is
reported rather than repaired inside the diagnostic.

A closer paper check identified two necessary extensions. First, its knowledge
graph includes each player's information even at nodes where that player is not
acting. Our initial forest uses only the acting-player IDs, so its passed gate
does not establish the full paper graph. The native extension exposes both
history identities to implement that correction. Second, Obscuro handles newly
sampled roots without saved histories by assuming an informed opponent there and
using an alternate value bounded by the prior search value and the leaf value.
That is an explicit approximation, not a reconstruction of hidden history.
[Paper, B.1 and C.1](https://arxiv.org/html/2506.01242v2).

Do not treat current uniform-weight CFR oracle checks as resolving: opponent
information-set grouping, reach probabilities, alternate values and root
coverage must all be connected before a playing-policy comparison.

## Native qualification failures and correction trail

V1/V2 dispatch attempts stopped before remote computation because their upload
manifests included non-uploadable build paths and an unused absolute Mac evaluator
path. V3 stopped before compilation because Cargo was absent from the worker
PATH. V4 exposed shared Cargo-cache contamination: parent and candidate source
hashes differed, but their binary hashes were identical and the new API was
missing. V5 separated build directories and verified the API/binary identity.
All failed outputs and protocols remain retained.

V5 then rejected a synthetic transition because the new checker compared raw
en-passant markers. The native representation omits noncapturable markers;
the referee's FOW position identity makes the same normalization. V6 compares
that identity plus move counters. Its negative controls still reject losing a
capturable en-passant right, including a capture forbidden by orthodox check
rules. The synthetic test confirmed 16 equivalent raw-marker differences.
This was a defect in the new checker, not evidence of an incumbent move-rule bug.

V6's dual-player knowledge graph passed its synthetic checks. Six private cases
completed, with useful expanded analysis retained in four; one further case
failed exact blueprint probability equality after export reordered its actions,
and one hit the unchanged 13-second UCI initialization deadline. Consequently
**the study failed**, despite those useful partial mechanics. No games launched.
The artifact review is `results/continual-native-v6-failure-review-2026-11-11.json`.

V7 preserves action ordering during blueprint normalization, keeps exact equality
as a contract, and adds a deliberately ill-conditioned probability fixture.
It serializes controller/UCI startup only, with no retry or longer deadline;
up to eight private-search/audit lanes still run concurrently. Fresh seeds,
separate source/build/output identities and the same coverage gate are registered
in `benchmarks/plans/sketch5-continual-native-2026-11-11-v7.json`.

## Resolving interface required after native qualification

A carried subtree is not yet a resolving policy. The next implementation must
explicitly distinguish all of the following:

- A history occurrence, its board, and its two private-history identities.
- The chance/sample prior and each player's own sequence reach in the previous
  search. The saved `tree.weights` in the current diagnostic are gadget weights,
  not a substitute for this decomposition.
- Opponent information sets at the retained boundary. Several histories may
  share one opponent information set, so a separate exit decision per board
  would give the opponent information it does not have.
- The saved strategy's conditional value at that opponent information set and
  the conditional chance distribution over its histories. Compute these from
  the previous profile and declared reach convention. Zero counterfactual mass
  means unsupported coverage; never silently invent a baseline by division or
  normalization. Newly sampled worlds require a separately declared informed-
  opponent approximation.
- Fresh optimizer tables in the changed game. Old strategy probabilities serve
  as the blueprint; old cumulative regrets do not.

In particular, the existing `equilibrium_pass_reach_weighted` API scales only
our side's root contributions and leaves the opponent's root contributions
unweighted. That convention is insufficient for a new gadget with unequal
conditional chance weights across histories sharing an opponent information
set. The new solver needs explicit root chance and opponent entrance reach,
with independent toy-game regret/value checks before native integration. This
is a requirement of the proposed construction, not a measured claim that this
alone explains historical losses.

Start with zero reach-gift refinement and fully reported blueprint coverage;
then add gifts and the Resolve/Maxmargin mixture as separately checked parts
of the same construction. Charge conditioning, transfer and all solving to the
actual turn budget in the eventual cold-versus-continual comparison. Maintain
fallback to a qualified cold search when no usable retained endpoint exists.
This fallback preserves playability; it must not silently relabel cold work as
continued analysis. The experiment should report how often it happens.

V7's exact-order export contract passed, including a measured 1.22e-15 difference
when deliberately reordering the synthetic distribution. Seven private cases
then completed, retaining expanded structure in six. The same CPU lane's UCI
startup again hit 13 seconds, so V7 still failed overall. A later three-second
resource snapshot showed three of that lane's four logical CPUs at 99–100% busy.
This supports contention as a plausible cause, without proving it. V8 retains
the exact V7 native binaries and changes placement: a single idle-counter sample
ranks disjoint NUMA-local lanes. Startup remains serialized and bounded;
private searches remain parallel, with fresh validation seeds. It neither
retries failed cases nor relaxes initialization or architecture gates.

## Completed native mechanics milestone

V8 completed on November 11 at 19:29 UTC; its independent artifact review passed
at 19:30. All eight private cases and source/binary/clock checks passed. Seven
cases retained expanded structure. Across 41,224 original nodes, the eight
rebases preserved 9,415 nodes and 167 expanded positions. Including nonacting
players' histories added 2,035 boundary roots over acting-only connectivity.
Six fresh CFR passes per retained tree agreed with the independent oracle.

Eight owned lanes (16 physical / 32 logical CPUs, no GPU) ran the diagnostics.
With measured CPU placement, startup took 1.15–6.56 seconds; no timeouts or retries.
The study reused V7's exact native source/binaries. Its complete gate and 97-pin
artifact review are stored at `results/sketch5-continual-native-2026-11-11-v8/gate.json`
and `results/continual-native-terminal-review-2026-11-11-v8.json`.

This qualifies native mechanics only. Fresh random seeds on reused development
positions do not create independent held-out strength evidence. The study chose
recorded own moves retrospectively, and the oracle uses uniform weights, not a
complete resolving game. There is still no new playing bot, no game score, and
no arena/default change. Grouped blueprint values and explicit root reach are
the next dependency; a playing controller and population comparison follow.

## Grouped resolving qualification (registered November 11)

The next isolated implementation computes saved profile values at a retained
boundary and gives the opponent one follow/exit choice per private information
set. It does not give a separate choice for each hidden board. Source chance
mass is an explicit input. At a boundary history `h` in opponent information
set `J`, its conditional chance is proportional to source chance times our
previous sequence reach. The opponent's own sequence reach is excluded from
this conditional distribution, and is recorded separately. Zero mass produces
an unsupported result; the resolver refuses it instead of inventing a value.

The native solver now has a separate experimental API accepting root chance
and opponent entrance probability. Chance weights both players' counterfactual
regrets; the opponent's entrance weights only our counterfactual regrets.
The API returns pre-update values so the external gadget and internal tree use
the same strategy profile. Fresh PCFR+ regrets are accumulated once per
information set. The old APIs and production controller are unchanged.

Protocol: `benchmarks/plans/sketch5-continual-resolve-2026-11-11-v1.json`.
Its first gate is default-off native parity, analytic conditional-value checks,
and an independent terminal-history oracle for 18 grouped-gadget scenarios,
12 passes each, covering both colors and zero/asymmetric probabilities. Then
eight parallel audits consume the frozen V8 trees without new chess search or
future referee information. All source and runtime identities are pinned.
No strength games launch from this protocol.

For these saved-tree audits only, source chance is explicitly uniform. Old
snapshot gadget weights are not relabeled as chance. These checks qualify
arithmetic under that declared model, not reconstruction of the prior playing
game. Unsupported current roots remain visible in coverage counts. The live
controller must maintain its own correct reach decomposition, handle new roots
and charge all maintenance and solving to its turn budget. Reach gifts,
Maxmargin, partial traversal and throughput improvements remain separate
unfinished parts of the architecture.

The registered resolver diagnostic completed at 19:44 UTC. All 216 oracle passes,
ten transactional negative controls, native parity and eight saved-tree audits
passed; artifact review at 21:52 verified 117 pins and independently reconstructed
the native source. Maximum oracle discrepancy was 2.22e-16. Eight parallel audit
lanes used 16 physical cores / 32 logical CPUs, with no GPUs or failures.

Among 4,055 retained histories, 39 were unsupported, all in the context that
retrospectively follows `e7e6` despite the diagnostic search choosing `e8c8`.
Those include 39 of 55 current roots in that context. This is a concrete missing-
coverage case to handle, not an on-policy failure rate. No recovery or chance
prior was invented to turn it into a supported solve. Seven other boundaries
had positive mass in every opponent group under the diagnostic chance model.

The playing architecture must now persist source chance and each player's
physical sequence reach across multiple rebases. The one-boundary diagnostic
starts each source root with unit player reaches; repeating that reset in a
live controller would discard earlier likelihood information. Gadget entrance
probabilities must not be mistaken for physical play or sample priors. New
worlds with no saved opponent history need the paper's explicit informed-
opponent approximation, and unsupported current roots need a declared refusal
or cold-search route. Qualify these transitions before comparing a fully
budgeted continual controller against a cold one. Native full-tree traversal
and repeated structural validation also remain throughput costs to measure.

### Correction to the multi-turn reach description

The paragraph above called for carrying physical-game reach across rebases.
That was too strong. Appendix B.2 and Figure 9 explicitly replace the previous
game with the new gadget game; the next blueprint is the previous search
profile in that game. Therefore the entry model must represent the CURRENT
search's chance events and opponent entrance separately, including its gadget
layers. It must not multiply all historical gadget entrances together or claim
to recover a full-game posterior. Cutting a tree without replacing its game
does preserve accumulated reach; constructing a new gadget replaces its entry
layer. The next diagnostic checks both operations and distinguishes them.
[Primary source](https://arxiv.org/html/2506.01242v2).

New sampled worlds keep our current native history and share our current
information set, but receive fresh opponent identities. They must match the
reference's current private view, own castling rights and legal actions before
native insertion. Their alternate value follows C.1: our utility is the smaller
of the new leaf value and the previous search value. For C.3, unknown previous
opponent reach is explicitly assigned zero, so the uniform half of the prior
still gives a new opponent group positive mass. This is a declared convention,
not an inferred probability. All-zero old reach gives a uniform prior.

These additions remain isolated under
`benchmarks/plans/sketch5-continual-entries-2026-11-11-v1.json`. No old protocol
or passed result changes. Unsupported carried groups still require an explicit
cold-search route; they are not silently converted to supported histories.

## First on-policy controller qualification

The explicit-entry/new-root V1 qualification passed and its independent artifact
review checked 121 pins. The new `Session` controller now connects these pieces:
private two-ply conditioning, dual-player knowledge closure over the full old
search frontier, fresh native regret state, grouped alternate values, informed
new worlds and a basic Resolve solve. Unsupported blueprint mass cold-starts
the whole search; it is never silently removed. Old default bots are unchanged.

A separate cold controller uses the same new solver and sample/budget settings.
Both use 32 target current worlds, an 8,192-node cap, depth-one Stockfish leaves
and the existing whole-turn budget including belief and transfer. Current histories
are preserved even if more than 32 survive. The initial prototype reads the largest
current strategy probability and does not use the historical commit guards.
This separates a coherent resolver comparison from combinations of old patches.

Expansion computes all leaf scores before changing the live tree. An evaluator
deadline leaves the old leaf intact; a completed expansion remains usable.
Incomplete initialization cannot publish an arbitrary partial root policy.
Basic Resolve's zero-entrance case is logged, and its reference value is explicitly
labelled chance-only then; Maxmargin and reach gifts remain unfinished.

Protocol `benchmarks/plans/sketch5-continual-controller-2026-11-11-v1.json`
registers four 24-ply on-policy diagnostic episodes: cold/continual, both colors.
The opponent is a private-view capture-greedy rule policy. Four disjoint Sketch5
CPU lanes run decisions concurrently; UCI initialization is serialized under its
existing deadline. These are mechanics episodes, not four scored full games.
The gate requires legal complete current policies, unchanged prior trees, clean
clocks/evaluator operation, and useful continued expanded structure for both
continual colors. No automatic strength games follow this diagnostic.

### Controller V1 failures and V2 repair

V1 completed 27 legal decisions across its partial episodes; the cold cases
finished their episodes, while continual white failed on incomplete root
initialization and continual black failed at UCI startup. White had already
retained expanded analysis on two decisions. These are diagnostic observations,
not scored wins or evidence of strength. All failures remain in
`results/continual-controller-failure-review-2026-11-11-v1.json`.

Inspection found that initialization did not reserve space for all current
roots' legal successors. Its conservative 256-successor check could refuse a
root expansion after retaining other branches. The failed turn did not save its
incomplete tree, so we cannot reconstruct its exact action/capacity condition.
V2 reserves exact initial successor counts before carrying or topping up worlds
and tests a complete 21-node opening policy at exactly that node limit. If the
retained current policy cannot fit, it explicitly cold-starts the whole game.

V2 has fresh seeds and outputs. It uses a diagnostic-only 45-second UCI startup
allowance to finish the architecture checks on the shared host, while reporting
separately whether every process meets the original 13-second allowance. It does
not claim to repair startup speed, and in-game budgets remain unchanged.
No strength games follow automatically.

### Next resolving question from actual controller traces

Basic Resolve repeatedly assigned zero entrance to all current worlds in the
completed cold diagnostics (785 and 213 readouts respectively). Those are
readout counts within searches, not move counts. This is a mechanism to study:
when the opponent prefers every alternate exit, our regret updates receive zero
entrance reach even though useful margin improvements may remain.

The paper's Figure 10 combines Resolve entrance with Maxmargin group selection
using `p_max = max_J p_follow(J)`. Once basic controller mechanics qualify, the
next coherent extension is that regime mixture with explicit current-game entry
metadata and a terminal-history oracle. It is not another commit-layer veto.
The existing basic Resolve uses a chance prior over groups; the paper's effective
root-selection representation has different reach-factor bookkeeping. Do not
swap weights into the old native API without specifying which factors belong to
chance and which to the opponent. [Obscuro, Figure 10](https://arxiv.org/html/2506.01242v2).

### V2 mechanics result

V2 finished at 22:24 UTC and its independent artifact review passed at 22:26.
The four short on-policy episodes produced 36 legal, complete, within-budget
decisions. All initializations took 1.63–5.12 seconds; the earlier startup failure
remains counted. Source/binary identity, actual clocks, private observation
inputs, unchanged old trees and cold/continual mode separation were audited.

The continual cases carried histories on 15 of 20 post-initial decisions; five
retained expanded analysis (238 expanded positions summed over those decisions).
Black needed five cold restarts: its minimum current-policy footprint was
9,288–25,560 nodes, beyond the 8,192-node cap. Transfer reached 1.23 seconds.
White recorded 1,236 zero-entrance readouts within its ten searches.

These measurements prioritize coherent regime selection and native persistent
state/storage work. They do not justify claiming stronger play, relaxing future
strength gates, enabling old unsafe carry flags or promoting a default.
Evidence: `results/continual-controller-review-2026-11-11-v2.json`.


## November 11, 22:38 UTC: continual Resolve/Maxmargin mechanics qualified

The new mixed resolver passed 576 exact terminal-history oracle passes across
48 cases, including both colors, unequal group priors, shared information,
zero conditional chance, and both pure-regime endpoints. Maximum difference was
2.22e-16; six malformed inputs were rejected. A separate read-only audit checked
140 source/input pins, native identity, default-off parity, clocks and all records.
The frozen native build was reused unchanged.

All four parallel 24-ply private on-policy episodes completed: 48 legal current
policies, zero emergency moves, evaluator restarts/hard kills or budget failures.
The continual cases carried histories on 18/22 later decisions and retained
expanded analysis on 10 (six White, four Black). The new mixture had positive
global entrance mass throughout; zero current-infoset entrance readouts were
observed. This is a new-seed diagnostic, not a controlled strength comparison
with the earlier basic-Resolve result. Four startup times were 4.19–12.32 seconds,
within the original 13-second limit, despite the separate 45-second diagnostic
allowance. Three continual decisions cold-started for capacity (10,227, 16,358,
12,959 required initial-policy nodes versus 8,192 available); one had no expanded
compatible history. Maximum transfer time was 0.542 seconds.

The implementation follows the paper's effective entrance mixture and alternate
value offsets. Group weights are opponent choices; only within-group weights
are chance. It retains simultaneous fixed-profile updates rather than the paper's
alternating schedule, zero reach gifts, top-one commit and the capped belief.
Positive global entry does not guarantee positive entry at our current information
set in every possible game. No safety or convergence guarantee is claimed.

**No full-game strength result, default change or upload.** Next: profile and
reduce the native/Python state-transfer cost and capacity-driven cold restarts,
then run fresh safety/full-game comparisons against cold search and the frozen
population. Do not rerun the completed mixed diagnostic.

Evidence: `results/continual-mixed-review-2026-11-11-v1.json`.
Job: `sketch5-continual-mixed-2026-11-11-v1`, completed 22:37 UTC.

Implementation: `research/continual_search/mixed_resolve.py`,
`session_mixed.py`; isolated controller/runner under
`benchmarks/continual_search/controller_mixed.py` and `mixed_study.py`.
Protocol: `benchmarks/plans/sketch5-continual-mixed-2026-11-11-v1.json`.
Independent arithmetic oracle: `benchmarks/continual_search/mixed_checks.py`.
Artifact review: `benchmarks/continual_search/review_mixed.py`.

The White start-position solve spent 4,654 of 4,660 updates in pure Maxmargin;
the later Black capture at ply7 spent 2,208 of 2,426 there. This verifies that
Maxmargin is active in real private searches, rather than merely an unused
option. It does not establish that the resulting choices are better. Retained
root counts are history occurrences (e.g.91 current histories versus68 distinct
belief boards at White ply4), not a claim of additional distinct physical boards.
Current expansion still cycles roots and uses native PUCT; paper-faithful
strategy-guided expansion and bounded partial-CFR remain architectural work.

## November 11, 22:55 UTC: native boundary is faster; overall study failed

The native cut/blueprint calculation matched the Python reference in all 31
paired audits (maximum difference 3.33e-16). Across three alternating timing
repetitions per boundary, summed median times improved by **97.54× for this
phase**, not for an entire move. Both native 24-ply episodes completed 12 clean
decisions; 18 decisions reused histories and 13 retained expanded analysis.
Default-off parity, 576 resolver oracle updates, six native fixtures and 14
transactional rejection checks passed. Independent source/terminal-hash review
verified 149 input pins and the derived native code.

**The overall gate failed.** The Python-reference Black episode could not finish
its third current policy. Its failed decision row was not saved before the
assertion, so the exact final phase is unavailable; preserve this limitation.
Two startups took 22.53 and 28.09 seconds, above the original 13-second limit
although within the diagnostic 45 seconds. The remote job is terminal failed;
its intermediate `progress.json` still says running and is not authoritative.

Native private conditioning now dominates transfer: up to 1.95 seconds, compared
with at most 0.039 seconds for the new boundary calculation. Next is moving that
private filter to native storage while comparing exact selected histories against
the reference, and saving failed decisions before validation. No games launched,
strength gain, default change or upload. Evidence:
`results/continual-native-transfer-failure-review-2026-11-11-v1.json`.


## November 11, 23:08 UTC: native private conditioning qualified

The new native filter passed **37 exact private-transition comparisons** against
the Python/referee reference, plus 30 rule-fixture comparisons covering both
colors, castling through attacked squares, en passant under check, promotions,
duplicate histories and empty support. Seventy invalid inputs were rejected
without mutation. Default-off parity and 576 mixed-resolver oracle updates
passed. Independent artifact review derived the new native source from the
original archive and patches, verified 159 input pins and terminal build hashes,
and checked all decision/attempt records and clocks.

Four parallel episodes completed **41 legal, within-budget decisions**. None used
an emergency move, restarted/killed its evaluator, or exceeded the turn budget.
Thirty-six decisions carried histories and 19 retained expanded analysis. One
transition had no compatible expanded history and cold-started explicitly; no
capacity restarts or zero-entrance readouts occurred. Both White episodes ended
in king captures by the candidate; the two Black episodes reached the declared
24-ply cutoff. These short capture-greedy episodes are mechanics evidence, not a
strength score or a controlled comparison with earlier trajectories.

Paired timings over the same frozen states measured **81.67× speedup for private
conditioning only**. During decisions, conditioning reached 0.00894 seconds and
total search transfer reached 0.09891 seconds. The earlier 1.95-second filtering
peak came from different trajectories and is not an end-to-end causal speedup.
All four startups were 4.23–9.83 seconds, within the original 13-second limit;
this does not erase the preserved startup failures in older studies.

Failed attempted decisions and private inputs are now logged before assertions;
post-build failures also save terminal source hashes. The previous native-boundary
study remains failed overall. No source/default promotion or upload occurred.

**Next:** isolate the protocol adapter and preregister normal-clock full-game
safety, matched cold-versus-continual and frozen-population comparisons. The
architecture's mechanics are ready for that test; its playing strength is unknown.
Evidence: `results/continual-native-condition-review-2026-11-11-v1.json`.
Protocol: `benchmarks/plans/sketch5-continual-native-condition-2026-11-11-v1.json`.
Job: `sketch5-continual-native-condition-2026-11-11-v1`, terminal completed.



## Full-game adapter and initial comparison (November 11)

`wire.py` now exposes the qualified controller through the official protocol.
V2 of the full-game runner compares it with an otherwise identical cold-search
control and the frozen Fogitos v5 release. Each game has a private-input, legal
move, clock, complete-policy and process-isolation audit; referee truth is read
only afterward. The original V1 preflight failure is preserved separately.

Four complete safety games passed, with 0/2 against cold and 1.5/2 against the
frozen release. The 16-way parallel screen then recorded two Stockfish startup
forfeits and stopped new admissions. It is draining its already-started games;
this is not a completed strength screen. No bot/source was adjusted mid-run.
The protocol is `benchmarks/plans/sketch5-continual-fullgame-2026-11-11-v2.json`.
A terminal review will supersede this partial status.


### V2 terminal review and V3 launch

V2 completed four safety and16screen games before the failed-startup stop drained.
The screen scored7/8 against matched cold and5/8 against frozen v5, including two
startup forfeits. All608candidate decisions across safety/screens used complete
policies and nonempty beliefs;321/438screen decisions reused expanded analysis.
No advancement: each comparison is only8/24and the runtime gate failed.
The independent review is `results/continual-fullgame-review-2026-11-11-v2.json`.

V3 uses fresh seeds and unchanged bots, budgets and startup limits. Its parent
allows up to16parallel games but only two concurrent constructors, queued before
bot process creation. Eight-process admission/failure-release tests and all
eight real safety startups passed; full games are running. This is a resource
repair to obtain the planned architecture evidence, not a new playing feature.
Protocol: `benchmarks/plans/sketch5-continual-fullgame-2026-11-11-v3.json`.

Retained capacity and endgame repetition remain hypotheses to revisit after the
frozen screen. The cold-control loss was an adverse material endgame with no
fallback. One v5 draw was rook/bishop/knight/pawns versus bare king; another was
bare kings, which is not a conversion failure. No changes were tuned on these
games before the V3 baseline comparison.

## November 12, 00:07 UTC: complete continual-search screen failed

The independent audit verified all 52 outcomes, 174 local pins and 1,393 unchanged
remote source/binary/package hashes. Safety scored 2/2 against each comparator;
keep those four games separate. The full screens scored **13.5/24 against matched
cold search** (13W/1D/10L) and **5.5/24 against frozen Fogitos v5** (5W/1D/18L).
The cold comparison includes one candidate forfeit at ply 90, from an invalid
exit value while constructing the next resolving gadget. No forfeits occurred
against frozen v5. Neither passes. No confirmation, promotion or upload occurred.

Startup admission worked on this cohort: all 104 constructors completed, at most
two concurrently, with unchanged startup deadlines. The longest pre-construction
queue was 81.35 seconds; waiting did not consume a game clock. This resolves the
observed research startup burst, not every possible arena startup environment.

Several tactical losses used complete policies and nonempty beliefs. Examples:
v5-03-White moved Nc3-b5 with its king exposed to a hidden rook on the d-file;
v5-06-Black played e4xf3, exposing its king on the e-file; v5-08-White played
Be2xg4, also opening the e-file. These are evidence to inspect, not proof that
any particular root sample contained the threat: roots were not recorded.

Code review found a deterministic exploration alias: selecting root i mod N and
exploring player i mod 2 gives every root only one exploring player when N is
even. The profile already enables king-aware material leaves; do not describe
that setting as missing. Native terminal markers still distinguish an actual
king capture from a capturable king; quantify effects rather than assume failure.
The exit-value crash could be roundoff near unit values, but its exact offending
value was not saved. The next bounded diagnostic will inspect root/player
coverage and tactical support before a fresh playing candidate is proposed.

Evidence: `results/continual-fullgame-review-2026-11-11-v3.json` and
`results/continual-startup-admission-review-2026-11-11-v3.json`.

