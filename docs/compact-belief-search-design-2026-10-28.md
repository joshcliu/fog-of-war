# Compact knowledge and robust backup search

Status: **design, not implemented or strength-tested**. The user requested a
concrete way to keep searching from incomplete knowledge when full-board tracking
is exhausted. This proposes one isolated backup on frozen Linux Adaptive. It does
not change the incumbent, the completed/running preservation cohort, or automation
state. Numerical settings below are proposed engineering choices, not measured
optima or an execution protocol.

The intended pipeline is:

```text
private observations + our actual moves
                  |
       persistent compact knowledge
          /                   \
 cheap threat bounds      bounded board completion
          \                   /
       shared observation-history search
                  |
        last completed legal policy
```

## Why this addresses the observed failures

The exact candidate retains support but cannot publish anything after its
million-successor cap. Backlog sometimes processes hundreds of millions of
transitions without reaching a current endpoint. The proposed knowledge tracker
does not require a complete board or a completed history-enumeration wave to stay
current. It can become less specific under uncertainty while preserving facts.
See the [game analysis](belief-preservation-game-analysis-2026-10-27.md).

The goal is not to rename an empty particle set. It is to maintain a different
representation whose update cost is bounded by a small set of board masks and
constraints. Search over complete hypothetical boards remains bounded and optional.

## 1. Representation: facts, possibilities, and proposals are different

Use a 64-square domain table. For a square not occupied by one of our pieces,
`domain[square]` is a subset of `{empty, enemy pawn, knight, bishop, rook, queen,
king}`. A singleton is a current certainty only if derived from observations or
a sound inference rule. An uncertain square can contain several alternatives.
This avoids assigning identities to indistinguishable rooks or promoted pieces.

Keep separately:

- Exact own pieces, current visible contents and the complete visibility mask.
- Last sightings with their private-event timestamps; these are historical facts.
- Total enemy piece count, known captures and conservative type-count bounds.
  Hidden promotions must be allowed; they change type counts, not total count.
- Possible castling/en-passant states and halfmove counters, with provenance.
  Unknown rights or counters must not be silently assigned convenient values.
- A bounded recent private-event window and its starting abstract state for joint
  consistency checks. Older events are summarized in the masks/constraints.
- Optional proposal preferences such as favoring a last-seen location. They may
  change sampling order, but cannot remove a hard possibility or create certainty.

Conceptually the exact information set `I(h)` should be contained in the compact
representation `K(h)`: `I(h) ⊆ K(h)`. We intend a sound overapproximation, not a
posterior probability distribution. That invariant needs proof for each update
rule plus exhaustive small-case tests; it is not established by this design alone.

**Never derive certainty from agreement among sampled boards.** A sampled subset
can exclude the real position. Even a previously complete main pool ceases to
justify exact deductions after a lossy reduction unless the deduction has an
independent proof. The compact tracker starts at the initial position and receives
every private event, including turns where normal search succeeds.

## 2. Updates: forget precision when needed, not the observation history's facts

On our move, update our exact pieces and remove any certainly captured enemy.
Enemy pieces do not get an extra move during our turn. Process both the post-own
observation and the subsequent opponent observation in their actual protocol order.

On an enemy move, expand possible enemy locations with an overapproximation of
FoW movement. A piece may have stayed while another moved. Sliders can traverse
squares that might be empty, but not a guaranteed blocker. Handle pawn direction,
captures, promotion, en passant and castling explicitly. The union of per-piece
possibilities may permit several pieces to have moved; that is lost correlation,
not proof that those joint configurations are real.

Intersect the result with the new observation, including negative visibility
information. Safe capture deductions are useful: when a non-pawn friendly piece
disappears on the enemy turn, a capturer now occupies its square. Its type can
remain a disjunction. Pawn disappearance needs the en-passant exception. A sighting
alone does not justify keeping that piece fixed through later enemy turns.

If a bounded inference procedure cannot finish, widen only the uncertain part of
the representation and reapply current observed facts. Mark precision loss. A
timeout never means that all positions are impossible. An actual conflict between
hard deductions and observed facts is an integrity error, logged with a private
trace; it must not be hidden by inventing a consistent board.

## 3. Cheap tactical checks before constructing worlds

For every legal action, propagate the certain pieces and possible attackers.
Use the project's FoW rules and `terminal`, not orthodox check restrictions.

Keep three distinct statuses:

1. A certain immediate loss, proven from hard facts.
2. No immediate king attack possible under the conservative attack overapproximation.
3. Unresolved: a possible attacker exists, but feasibility or its importance is unknown.

An upper attack map can certify absence of an attack if it contains every possible
attack. Its presence cannot certify that the attack is feasible. Unknown blockers
and joint piece counts matter. A bounded feasibility check returns witness,
infeasible, or unknown-on-timeout; the third must never become a safety certificate.

Prefer a certified immediate escape over a move with an unresolved immediate
king-loss possibility when one is available. If every action is unresolved, keep
all candidates and let bounded search rank them. This prevents a loose possibility
map from declaring the whole board forbidden. No long-term safety guarantee follows
from an immediate-attack certificate.

## 4. Produce a few complete scenarios, each explicitly labeled approximate

Proposed cap: **64 ordinary completions plus 16 threat-directed completions**.
Start with a small complete batch rather than waiting to fill either cap.

A completion must have exactly one occupant per square, our exact army, plausible
enemy counts/promotion accounting, kings appropriate to a nonterminal game and
consistent metadata. Crucially, require `Evidence::matches`: both the visible
contents and the *entire visible-square mask* must agree. Merely putting the known
pieces in the right places is insufficient. Its legal root actions must also match
the actions available from the actual private input.

Proposed joint check: find a legal witness through the last two opponent turns
(at most four plies), starting from the saved abstract state and using only our
actual moves and private observations. This checks one-move transitions and recent
captures. It does not verify the unrepresented earlier trajectory. If the witness
search times out, do not call that candidate validated.

Use bounded backtracking with the most constrained placements first, resume its
cursor, deduplicate complete current states and diversify by king location and
near-king threat geometry. This is a proposal generator, not a uniform sampler of
all histories. No proposal weight should be advertised as the true probability of
a hidden board.

Threat completions additionally request a feasible attacker on a king line, a
candidate king destination, or a recently vacated capture square. They pass the
same completion checks. A square appearing in a possibility mask is not sufficient
to manufacture a threat. Include those witnesses for all root moves' stress checks,
not only for the move that requested them.

Keep these worlds in a separate `AbstractScenarioSet`. They cannot replace the
main exact pool, inherit its old search tree, or be labeled recovered exact support.
A full private-history witness could later upgrade a world in a separate recovery
mechanism; it is outside the first candidate.

## 5. Search policies conditioned on observations, not on hidden board IDs

The concrete initial horizon is **our move, one enemy reply, our next move**.
At every action, calculate FoW terminal outcomes before heuristic evaluation.
Use the existing depth-one Stockfish bridge at nonterminal frontier positions;
unknown squares are never passed to it as if they were empty. Its value remains a
perfect-information leaf approximation, not a calibrated FoW winning probability.

Every one of our decision nodes is keyed by our action/observation history. The
history includes the observation immediately after our move as well as the one
after the enemy reply. Hidden enemy move IDs and board indices are excluded. All
scenarios with the same private history share the same next-action distribution.

For example, if the enemy queen might be left or right and our next observation
does not distinguish them, search must choose the same continuation in both.
It cannot claim the value of defending left in one board and right in the other.
A move that reveals the queen can create distinct observable branches, allowing
different responses. This gives information an instrumental value without adding
an arbitrary reward for the number of newly visible squares.

Retain all legal root actions for the initial tactical sweep. Expand further in
balanced batches; incomplete actions receive no free optimistic score. For a first
prototype, the frozen observation-only enemy policy supplies the nominal replies,
using only the enemy's simulated observation. This is an explicit policy model,
not an equilibrium claim. Its missing earlier private memory is a limitation.

Also evaluate the same candidate policy against an enemy allowed to choose its
worst reply using the complete scenario. This deliberately stronger enemy is a
stress test for tactical vulnerability, not a prediction of what the real opponent
knows. For this three-ply horizon, enumerate replies in completed stress passes;
until the pass is complete, report the result as a partial stress check. Our future
actions remain shared by our observations even in this pessimistic evaluation.

This bounded backup avoids claiming to reconstruct the opponent's historical
information sets from an invented current board. A later integration with the
two-sided Obscuro solver would need a separately reviewed opponent-history model.

## 6. A precise, limited robustness objective

For a complete candidate observation policy `π`, define:

- `V_nom(π,s)`: its value in ordinary completion `s`, under the declared nominal
  enemy reply policy, with our continuations respecting private observations.
- `V_stress(π,s)`: its value against the fully informed worst enemy reply within
  the searched horizon, with the same restriction on our continuations.

One proposed fixed ranking is:

```text
J(π) = 0.8 × mean_s∈ordinary V_nom(π,s)
     + 0.2 × min_s∈ordinary∪threat V_stress(π,s)
```

Normalize frontier values using the incumbent's scale, with true terminal wins
and losses handled exactly. A zero-count ordinary or stress branch is unavailable,
not a zero value. No mean is calculated over a biased subset of root actions that
happened to finish first. Apply the hard immediate-safety checks before this score.

The 80/20 split is a **proposed risk preference**, not a learned probability or a
claim that the enemy chooses malicious boards 20% of the time. It should be locked
before held-out diagnostics rather than tuned on screen wins. The minimum operates
over feasible sampled scenarios and completed reply checks; it is not the minimum
over every state compatible with the full history. Avoid calling this globally
safe, Nash-optimal, or a guaranteed lower bound on true FoW value: approximate
frontier values, missing worlds and limited depth prevent those claims.

Optimize one shared policy. For a small horizon this can use regret matching over
the observable decision nodes, retaining a candidate only after an evaluation
pass of the complete policy. The fixed nominal evaluator, worst-reply evaluator
and scenario selector must all see that same policy. Do not independently optimize
our continuation inside each world's evaluation. The first version need not change
the normal game's successful search policy or solve a new full-game equilibrium.

An explicit finite-game construction makes the objective implementable: a hidden
initial chance node chooses the nominal branch with weight 0.8 or the stress branch
with weight 0.2. The nominal branch chooses an ordinary world uniformly and uses
the fixed observation-based enemy reply policy. On the stress branch an adversary
chooses a world before our root action is drawn, and subsequently chooses the enemy
reply with full scenario knowledge. Our information sets merge both branches
wherever our action/observation histories match. Regret updates can then operate on
this small zero-sum game. The branch/world selector cannot observe our private
random draw in advance or change the world later to create a different threat.
Convergence in this surrogate game, even if achieved, would not establish
optimality in the actual FoW game. Keep an average policy from completed iterations
and evaluate it in full before publication; a partial update is scratch state.

```text
on private event:
    update compact knowledge from the event, independent of main pool health

when normal search has no completed current policy:
    published = legal knowledge-based move for the current observation
    start fresh scenario generation from current compact knowledge
    while time remains:
        produce a small complete batch of checked ordinary/threat scenarios
        update the three-ply nominal/stress game, sharing our observable histories
        complete an action-coverage pass and a policy-evaluation pass
        if both completed: atomically replace published
    return published
```

Adding scenarios changes the surrogate game; re-evaluate the previously published
policy on the new complete batch before comparing a replacement. Do not retain an
old high score that was calculated before a newly discovered threat was included.

Illustrative one-step values, not measurements or win probabilities:

| Move | Ordinary sample mean | Worst checked value | 80/20 score |
| --- | ---: | ---: | ---: |
| Grab material | 0.62 | -1.00 | 0.296 |
| Protect the king | 0.40 | 0.40 | 0.400 |

The first move has a larger average, but the second survives uncertainty about a
dangerous hidden placement. A worst-case score by itself can be excessively timid;
the declared blend provides an explicit compromise. Its efficacy remains empirical.

## 7. Deadline behavior is part of the algorithm

Update compact knowledge every turn, even while the full tracker is healthy. Use
the new backup policy only when the incumbent lacks a completed current policy.
Charge all knowledge/backup work to the existing total-turn deadline; retain the
existing clock controller and the main tracker for this isolated experiment.

Proposed backup cap: `B = min(1 second, remaining turn time - 50 ms)`; if nonpositive,
return the already prepared legal move. Initial engineering split: up to 20% of B
for completions, 10% for the tactical sweep, the remaining time for balanced policy
evaluation/expansion, all including engine calls and finalization. Unused phase
time can go forward; limits never create extra wall time. These costs need remote
profiling before a scored protocol is declared.

Maintain two buffers: a published legal policy and scratch work. Initialize the
published choice from current compact facts, with the existing legal fallback as
the last resort. Commit a new policy only when its compared action batch and
evaluation pass are complete. On timeout, retain the completed policy and discard
or suspend scratch work. A previously published *past-turn* policy is not current
merely because its move happens to be legal now.

No complete board within budget means a knowledge-based decision still exists.
It does not mean the belief is contradictory or justify replaying an old board.
No promise is made that the partial board will always be informative enough to
avoid a bad move. Report separately `knowledge-only`, `abstract-search`,
`normal-search`, and `emergency-legal` decisions.

## 8. Validation before a strength claim

Implementation should live independently under `benchmarks/compact_belief/`,
copied from frozen Linux Adaptive, with one default-off flag. No combination with
the 4096-board/timing/anytime/recovery experiments is implied. Builds and tests
must acquire the chosen host's compute slot; existing cohorts stay on Sketch5.

The first milestone is an offline engineering prototype with these checks:

1. Exhaustive small FoW histories: every exact state remains admitted by the
   abstract masks; every claimed certainty agrees with all exact states. Include
   hidden captures, ambiguous same-type pieces, promotion, en passant and castling.
2. Every completion matches current observation, visibility and action legality,
   and has the required recent-window witness. Label its full-history status.
3. Synthetic indistinguishable-world cases: identical private histories must have
   identical policies. Revealing information may split them; hidden labels may not.
4. Interruption after every work boundary: no stale states, missing deadline
   accounting, optimistic incomplete action values, or lost published policies.
5. Long unseen private histories with depletion: measure knowledge precision,
   first-completion latency, completed backup-policy rate, immediate-loss rates,
   false threat frequency and the fraction of turns where all moves are unresolved.
   Post-inference truth labels never enter inference or action selection.

The already inspected games are development illustrations only. Before executing
held-out diagnostics, save a separate protocol with fresh seed families, a numeric
availability/safety gate, source/binary identities, fixed settings, resource limits
and stopping rules. A diagnostic pass precedes 8 safety and 24 balanced normal-clock
games against the frozen incumbent. The established 15/24, zero-forfeit gate and
separate 100-game confirmation/replication requirements still apply. No jobs were
launched as part of writing this design.

## Research grounding

[Darkboard's metapositions](https://www.ijcai.org/Proceedings/07/Papers/394.pdf)
motivate storing a compact superset instead of an explicit list of every possible
board. Its Kriegspiel rules and search are different; our square domains, FoW
updates and scenario bridge are an adaptation, not a reproduction of that bot.

[POMCP](https://proceedings.neurips.cc/paper_files/paper/2010/file/edfbe1afcf9246bb0d40eb4d8027d90f-Paper.pdf)
motivates planning with histories of actions and observations. Its POMDP model
does not itself solve our strategic two-player game or validate approximate board
probabilities. We borrow the observability discipline, not its guarantees.

[Penumbra, section 5.1](https://arxiv.org/html/2110.01810#S5.SS1)
discusses compact summaries and warns that separately evaluating determinizations
can introduce strategy fusion. It also illustrates that a summary computed from
a sampled set can omit a real piece. That is why hard knowledge here must be
maintained from private evidence, not just summarized from surviving particles.

[Obscuro, section 3](https://arxiv.org/html/2506.01242v2#S3)
provides the existing information-set search and perfect-information leaf-evaluation
motivation. Its reasoning about opponent information is richer than the bounded
nominal/stress backup proposed here. Successful integration must preserve that
distinction instead of describing the backup as equivalent game solving.


## First implemented subset: compact backup v1

The user authorized implementation and a 24-game test. The first independent
experiment implements the persistent square/type abstraction, exact current
facts, capture occupancy constraints, conservative immediate king escape filter,
and separately labelled approximate board completions. It uses a one-ply
all-action search with native terminal checks and the frozen depth-1 Stockfish
evaluator. The score is 80% ordinary-proposal mean plus 20% worst completed
scenario. Each board is an atomic all-action batch; an interruption preserves
the last completed current-turn decision.

This deliberately tests a bounded subset of the design above. It does not yet
implement three-ply continuation search, recent-history witnesses, calibrated
probabilities, or the finite-game robust solver. There is no strategy fusion in
the root policy: one move is selected for all scenarios and no future
world-dependent decisions are optimized. Unknown enemy castling rights are set
to zero and the halfmove clock to zero in synthetic completions; those are
approximation choices. Exact own rights, observable en passant and current legal
actions are checked. Generated boards never enter the exact belief.

The opt-in source is `benchmarks/compact_belief/`; the fully declared validation
and 8-safety/24-screen sequence is
`benchmarks/plans/sketch5-compact-belief-v3-2026-10-28.json`. V1 failed a move-order
unit check; V2 stopped after one ordinary loss and one evaluator forfeit. Both
are preserved. V3 additionally enforces the hidden origin vacancy implied by an
observed en-passant opportunity, with a regression for the exact failure history. All builds and games
run sequentially on Sketch5 with the established source and compute locks.
No improvement is established until the registered evaluation completes.
