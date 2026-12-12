# Short forcing-attack certificates: development diagnostic

The offline checker passed 28 declared contracts. On the known White decision
at ply 74 of safety game 2403103 Black, `f2-f3` leads to a king capture after
all 17 Black replies in the sole recorded exact private world. The historical
bot instead played `Bf4-c1`. This is a development example already identified
by postmortem analysis, not an independent discovery or a new game win.

[Protocol](../benchmarks/plans/macos-misty-forcing-proof-2026-11-04-v2.json)
and [results](../results/macos-misty-forcing-proof-2026-11-04-v2/audit.json).

## What was implemented and tested

`benchmarks/misty_forcing_proof/proof.py` checks a specified action against every
world in a small exact belief, and every legal opponent reply within each
world. It requires the current endpoint, digest, generation and full support;
inherited truncation, dropped work, sampled/partial support and stale metadata
are ineligible. A complete certificate includes the reply set and visible
king-capture continuations. The API assumes the caller supplies honest support
provenance; it does not reconstruct or independently certify that history.

The first action must move a pawn or capture. That resets the halfmove clock
and prevents a return to any pre-action repetition position in the short
continuation. Quiet moves are deliberately ineligible because the retained FEN
interface does not contain full repetition histories. Official Fog of War move
and terminal rules are used, including king-capture precedence. A deadline or
node-limit exit cannot produce a partial certificate.

The tests cover the known example and its color reflection, full reply-set
equality, visible winning continuations, support/observation corruption,
cancellation at three traversal prefixes, an expired deadline, the old
halfmove-clock boundary, en passant, all four promotions and adjacent kings.
A synthetic second world with the same private observation refutes the attack:
Black can play `Nc4-a3` without losing its king immediately. Reversing world
order still refutes. This checks that an optimistic result in one board cannot
override a counterexample elsewhere.

The diagnostic used sealed private roots/observations and synthetic boards,
never a referee replay board as a decision input. Its real-world provenance
comes from the already recorded native private ledger: enumeration complete,
one retained/root world, and no earlier truncation or dropped continuations.
That ledger was not rerun by this diagnostic. Execution was local, under the
compute lock and memory monitor; no Stockfish process, native rebuild, playing
game or GPU work was launched.

## Failures and limits

V1 failed a fixture check: moving the hidden king from g4 to f6 made g4 empty,
changing the observation because White's pawn on g3 could then advance. The
kernel and known example were unchanged. V2 preserves occupancy with a hidden
black pawn on g4, giving the declared observation-compatible synthetic
counterexample. V1's source snapshot, protocol and failure remain preserved.
V2 also saves partial test evidence before each assertion.

This is a **single-action certifier**, not a playing bot or an automated move
finder. It was explicitly given the known `f2-f3` candidate. No independent
activation rate, whole-turn integration, Linux timing overhead or strength gain
has been demonstrated. A follow-up must predeclare unseen private streams,
scan eligible moves without hindsight hints under one shared budget, preserve
the original move on non-proof/deadline, and independently validate any selected
certificate. It must not relax exact-support requirements to make it activate.

The active seed-only/combined repair study is unchanged. Nothing from this
diagnostic is included in those binaries, the packaged checkpoint or defaults.

## Fixed private-stream follow-up: failed usefulness gate

The separate automatic finder is now implemented and tested offline. It scans
UCI-sorted private legal pawn moves and captures under one shared limit: 250 ms
or 10% of the recorded turn budget, whichever is smaller, and 50,000 successor
nodes. It stops at the first complete certificate; disabled, expired and
uncertified calls retain the original move. It takes no hand-selected move hint.
No playing controller imports it.

The [preregistered stream study](../benchmarks/plans/macos-misty-forcing-streams-2026-11-04-v1.json)
fixed twelve parent Idle Budget histories: the first two balanced screen pairs
from each completed timing arm. This selection ignores outcomes and is disjoint
from the forcing development game. These are previously archived research
games, not a claim that every stream was globally unseen in other audits.

[Results](../results/macos-misty-forcing-streams-2026-11-04-v1/audit.json):

- 578 total decisions, 182 eligible; 396 excluded for incomplete/truncated
  support or a support size outside the fixed limit.
- 1,783 candidate actions examined; every one was refuted. Zero certificates,
  zero changed decisions, zero missed-proof games, against a required two.
- No scan exhausted its deadline. Mean eligible scan time was 2.36 ms and the
  maximum 8.61 ms on this Mac. These are not Linux turn-overhead measurements.
- Eligible positions were not confined to the opening: 55 at plies 0–19,
  40 at 20–39 and 87 at 40 or later; median ply 38, maximum 171.

The default-off, cancellation and automatic development checks passed. All
private selections were sealed before the separate post-decision audit stage.
With no selected certificates, that stage had no new certificates to validate
against truth; it does not demonstrate prospective certificate accuracy.

The usefulness gate failed. No integration or strength games follow, and the
world limit, time limit and case set will not be widened after inspecting this
result. The known tactic demonstrates a real mechanism, but this fixed sample
does not support investing in it as a strength feature. More scan time would
not explain the negative result because every scan finished.
