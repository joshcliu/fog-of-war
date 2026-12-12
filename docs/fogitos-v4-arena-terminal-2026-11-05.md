# Fogitos v4 development: matching the arena's royal ending

The 150-game arena survey found that every one of its 138 king-capturability
endings was still an expandable native search node. The existing leaf shim
scores those leaves correctly before expansion. This is a concrete structural
mismatch, but its contribution to losses and the effect of repairing it remain
unmeasured. The repair is an independent candidate, not a claim that v4 is ready.

The opt-in `--arena-terminal` arm starts from the exact EP-repaired combined
correctness release. It marks a node terminal when the **previous mover** has
left its king capturable, assigns the winner's signed value at roots and
children, and refuses subsequent expansion of that terminal node. A threatened
current player still gets its normal legal actions. The native and Python rule
paths agree. Other game variants, repetition handling, search budgets, belief
maintenance, root sampling, evaluator and emergency policy are unchanged.
The setter defaults false and rejects changes to an existing tree.

Both evaluation arms emit compact stderr records for seed, source of decision,
retained-world count, completion/truncation, roots, iterations, nodes and elapsed
time. Production v3 only writes most of this into temporary files, leaving us
with move-pattern signatures rather than definitive fallback labels. Logging
does not expose referee truth or alter action selection.

The registered Linux study is
`benchmarks/plans/sketch5-misty-arena-terminal-2026-11-05-v2.json`.
It builds separately under the source/compute locks, checks official-referee
agreement on synthetic color-reflected fixtures and the fixed arena sample,
requires exact disabled native/controller parity and the existing solver
arithmetic regressions, then runs eight safety games and 24 balanced-color
180+2 games against the EP-repaired parent. All stages stop on failures;
no automatic confirmation, default change or arena upload occurs. Historical
board audits are diagnostic only; full boards never enter the playing policy.

The earlier visible-threat emergency and unseen-exposure experiments are not
silently revived. The latter failed its activation gate in its registered
sample; older bundled emergency arms also failed their screens. The arena
sample provides new examples, but a broader emergency replacement needs a
separate protocol and fresh gameplay validation. Avoiding one visible attack
does not certify safety against hidden attackers.

The user's descriptions of Foggy Fischer and the leading teams are useful
leads. No public implementation was verified in the searches for this work,
so they are not treated as established facts or benchmark identities.

## V1 preflight and harness failure

The Linux build passed, as did exact disabled native parity, 1,164
referee/perspective cases, 4,774 terminal-child checks, 210 cases retaining a
threatened current player's escape turn, the 36 counterfactual arithmetic cases
and seed-once contracts. These are correctness diagnostics, not playing strength.
The first controller check stopped before producing a decision: extraction
order made the frozen parent source appear newer than its extension, triggering
the existing stale-build check. No safety or strength game ran.

V2 preserves verified ZIP timestamps when extracting the immutable control,
without changing its bytes or disabling its health check. Candidate semantics
are unchanged. It uses new output/build directories and fresh seeds, preserves
the V1 failure and source snapshot, and repeats all gates before any games.
It also archives the runner sources with each job. The normal-game ply ceiling
is 1,000, matching the official referee's arena limit.

## V2 preflight completed

At 22:59 UTC, V2 passed all native/referee, arithmetic, seed-initialization and
whole-controller checks. Both disabled controller fingerprints exactly match
the frozen parent. Both enabled controller fingerprints also match on these
two private-root cases; neither their moves nor search trees changed. Thus the
patch demonstrably fixes the audited terminal fixtures, but these controller
examples do not demonstrate a decision or strength benefit.

The runner has entered admission for the first of eight safety games, with
zero completed games at this snapshot. Its 24-game comparison follows only if
all safety games pass. Evidence is in
`results/sketch5-misty-arena-terminal-2026-11-05-v2/preflight.json` and
`progress.json`. The EP-only v4 package remains unuploaded; this experimental
patch has not replaced it or the active v3.

## The Foggy Fischer comparison needs more than fallback repair

All six games against its v4 in the frozen survey were reviewed for material
losses: 0W/1D/5L, 0.5/6 points. None of the five losses has a matching emergency
tail; that is a negative signature result, not proof of their internal modes.
Four losses first reached material leads of +9, +3, +7 and +6 before ending
at -12, -9, -13 and -9. Median opponent move time was roughly three seconds
in each game; timing cannot establish its algorithm or whether it randomizes.

In `klu5y3u2`, Black's `37...Rxa5` took a pawn and placed the rook where an
already visible b4 pawn immediately captured it; Black did not recapture on
the following turn. This is a concrete search/guard attribution target, not
proof that all sacrifices are bugs. Other queen/rook losses involve hidden
attackers or ordinary exchanges. The next diagnostic should recover the
search proposal, guard stages and retained support on such private histories
before introducing another material penalty.

Evidence: `results/arena-fogitos-v3-monitor/survey-foggy-detail-2026-11-05.json`.


## November 6: completed strength screen and independent audits

The isolated terminal-node correction finished all24games at **10.5/24points
(9W/3D/12L)** against the frozen EP-repaired combined parent, with zero forfeits.
It does not pass the15-point advancement rule. Its eight preceding safety games
scored2/8descriptively. No confirmation, default change or upload follows.

The independent Linux audit verified all32replays, both private histories,
clocks, actual source/native bytes, generated commands,43attempts,38host-admission
gates and all saved scores. It rejected18deliberately corrupted records. Thus
this is a clean negative strength result, not an infrastructure failure.
Evidence: `results/sketch5-arena-terminal-cohort-review-2026-11-06-v1/audit.json`.

The separately registered full-game attribution checked all24screen games and
both players:1,110candidate decisions versus1,107parent decisions. The candidate
used search1,107times and emergency moves3times; the parent used6emergencies.
All three candidate emergencies were in the71209108Black loss with zero current
boards, unfinished previously truncated enumeration, and final material-1.
This is a real exhaustion case, but it does not explain the other11losses.

Of those11search endings,9were already down5–24material points, and10had no
zero-risk action in the recorded independent sample. The exception was
71209111Black, ply23: Bxc3 exposed the king on the e-file. The guard saw36/207
modeled immediate losses for that move, and zero modeled losses for many other
moves. It retained Bxc3 because its value(+0.1773) exceeded the best zero-risk
alternative Bg4(-0.0666) by0.2439, outside its unchanged0.2band. This is a policy
tradeoff, not a missing guard or proof that changing that threshold would win.
The actual white rook on e1 was hidden in Black's private observation; truth
was used only afterward to explain the loss. All original inputs and thresholds
are preserved.

The candidate also had249expired catastrophe checks and122expired material
checks. Eight immediate queen/rook captures involved a previously knowable
attack; six had equal immediate recapture credit, so raw counts are not blunder
counts. The full evidence is
`results/sketch5-arena-terminal-gameplay-review-2026-11-06-v1/audit.json`.

The independent, preregistered catastrophe-shortcut study launched after both
audits. It starts from the frozen EP-repaired combined parent and excludes this
failed terminal-node feature. It preserves completed guard decisions and the
0.2king-risk band; it tests redundant guard work, not belief recovery or a new
risk threshold. Information-costV2 remains a separate Mac screen.
