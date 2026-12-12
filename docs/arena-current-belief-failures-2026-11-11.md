# Current arena belief failures, November 11

The current arena snapshot places Fogitos at **22nd, 1712.64**, versus
**2023.61** for fifth place. Arena **v4 is the local fogitos-v5.zip** diagnostic
release, SHA-256
`55b47361933f97323906b4242aed4f0ecff2d9b566791ee57a8a77670d2dc62d`.
Its active-version record is 258 wins, 65 draws and 365 losses in 688 games.
The displayed rating belongs to the team; the active-version record does not
control for opponent selection. These numbers are a dated snapshot, not a
controlled comparison or a claim that another team's implementation is known.

## Bounded public and private audit

A rule sealed before collection selected the newest previously uncached win and
loss in each color for Fogitos and the current top five, from twelve metadata
rows per team/color. There were 22 distinct selected games; Greek Gift v27 had
no losses in the sampled pages. All 22 ended normally by king capturability.
Public protocol reports were empty. Replaying the official rules verified
4,154 private observations, legal moves, clocks and endings.

Four Fogitos private stderr tails were then retrieved from the official logs
endpoint using the team credential from its registration email. The token was
neither printed nor saved. Decoded moves, sources and final private observations
match the public replays. The retained tails contain 38 decisions, six emergency
choices, no malformed FOWTRACE records and no evaluator restart or crash in the
critical decisions. The limited tails and outcome-stratified sample cannot
estimate the population emergency rate.

### White loss: a visible threat ignored

In [8nuyq4pi](https://www.mit.edu/~6.7980/fow/?tab=arena&game=8nuyq4pi),
Fogitos's king is on e1 and an enemy rook is **visible on g1** at ply 52.
The f1 square is visibly empty. Fogitos plays b3-b4 instead of removing that
certain attack. Rh1xg1 and Ke1-e2 avoid immediate capture on the actual board;
that latter statement is a post-decision referee audit, not hidden information
supplied to the bot.

The private trace establishes the cause of this particular choice:

- Plies 48, 50 and 52 all have `source=emergency` and zero current worlds.
- At ply 52, belief work uses 3.018 seconds of a 4.168-second allowance.
- There are 262,144 input worlds and unfinished enumeration; the current
  snapshot is labelled partial, not an exhaustive contradiction.
- There are zero search iterations, roots and commits. `kingGuard` is null.
- Idle Budget tries 402 extra slices but produces no current-endpoint board.
- More than 138 seconds remained at the start of the turn. The game was not
  lost by running out of clock or an evaluator crash.

The code initializes the emergency action to the alphabetically first legal
move. Its sampled-world king guard runs only on the search/commit path. Thus
it does not protect an empty-current-belief decision. Pending historical work
is not a usable current state, even when the pending/input pool is large.

### Black loss: material disappears during emergencies

In [4yyjj12b](https://www.mit.edu/~6.7980/fow/?tab=arena&game=4yyjj12b),
plies 33 and 35 are also recorded emergencies with no current worlds. The first
plays a7-a5 while a visible enemy rook on e1 can take Qe8; the next plays a5-a4
while the enemy rook is visible on e8 and our rooks can recapture it. Material
then falls sharply. Search briefly resumes with three worlds at ply 37, before
another emergency at ply 39. The fatal attacker is hidden on that final turn.

This is not a claim that recapturing guarantees a win, or that every material
trade was bad. It identifies actual emergency decisions at the start of the
collapse, rather than inferring them from move time or move appearance.

The two sampled wins, dgrriva3 and fmzurnqp, use search throughout their retained
nine-decision tails. The latter still has a large pending backlog: backlog alone
does not imply failure if some current boards reach the endpoint.

## A narrow repair tested and rejected for advancement

An isolated emergency filter was implemented with defaults off. It accepts only
the current private observation, privately derived legal actions and recorded
decision source. It takes an immediate visible king capture if available.
Otherwise it changes the alphabetical choice only when a visible attacker on
a known-clear path certifies immediate king loss, selecting the first legal
action without that certificate. Unknown squares never count as empty; absence
of a certificate is not safety. All non-emergency decisions remain unchanged.
A deadline retains the original choice. This is narrower than the earlier
material/exposure heuristic and contains no learned or sampled hidden boards.

The six contracts passed, covering disabled/source parity, unknown rays,
royal captures while our king is attacked, all-losing actions and cancellation.
A fresh protocol selected six further games per color from the already frozen
metadata pages, excluding all development/prior cached replays and ignoring
outcome. The decision phase was sealed before the referee-state audit.

**Result: 107 recorded decisions, eight emergencies, zero changes.** All eight
emergencies came from one game and had incomplete enumeration, not an exhaustive
empty result. There were
zero false certificates, illegal actions, deadline failures or introduced
immediate losses. Maximum policy time was about 0.070 ms locally. The usefulness
gate required improvements in two distinct held-out games; it failed at zero.
No games, controller integration, release or default change follow from this
diagnostic. No further traces were added to try to pass the failed gate.

The motivating visible-rook failure is real, but the filter did not address
these eight held-out emergencies. That is an activation failure, not a measured
strength regression. The pending-history bottleneck and threats hidden before the choice
remain unresolved. The already qualified controlled-growth/tactical-refresh
Misty cohort is still separate; this failed filter will not be bundled into it.

## Evidence

- Public selection and replays: `results/arena-goal-2026-11-11/`.
- Official-rule audit: `replay-review.json` in that directory.
- Private cross-check: `private-review.json`; raw/decoded tails under `private/`.
- Diagnostic: `benchmarks/plans/local-misty-certified-emergency-2026-11-11-v1.json`.
- Sealed decisions and result: `results/local-misty-certified-emergency-2026-11-11-v1/`.
- Policy: `benchmarks/misty_certified_emergency/policy.py`.

The initial public collector's stdout was still open when its receipt was made;
the subsequent audit explicitly excludes that mutable log checksum, and
rehashes every selected data artifact. No game-data or selection mismatch was
found. These are diagnostic observations, not new strength scores.
