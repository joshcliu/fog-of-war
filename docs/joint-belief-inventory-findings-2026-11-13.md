# Private capture history rejects most experimental neural proposals

The new, training-only mechanism study found that roughly **76% of the saved
neural placements violate necessary piece-inventory constraints**. This affects
both the joint decoder and its matched control. It concerns the experimental
neural sampler, which is not integrated into Fogitos; it does not establish
that the arena incumbent generates these impossible boards.

| Fixed model | Impossible / 8,192 proposals | Fraction | Contexts with no valid proposal among 64 |
|---|---:|---:|---:|
| Prefix-independent control, seed 101140001 | 6,271 | 76.55% | 6 / 128 |
| Prefix-independent control, seed 101140002 | 6,216 | 75.88% | 8 / 128 |
| Joint, seed 101140001 | 6,239 | 76.16% | 6 / 128 |
| Joint, seed 101140002 | 6,202 | 75.71% | 8 / 128 |

Both fixed joint seeds exceed the preregistered 1% mechanism threshold. This
justifies investigating constrained generation. It does **not** overturn their
failed held-out prediction gate or establish a stronger playing bot.

## Concrete example

At ply 24 of `1hcxuxwc`, White's private capture ledger already contains two
enemy pawns and one bishop. The first proposal from each joint seed places
eight enemy pawns on the board. Together with those two captured pawns, that
requires ten original pawns. Its combined living-plus-captured inventory also
contains no knights and two queens. It cannot be a continuation of the initial
position, despite matching the current observation and surviving-unit count.

For each joint seed, 63 of 64 proposals in this context fail the new check.
The saved facts and complete proposals allow this example to be inspected without
access to the hidden actual board. The actual board is used separately to audit
the check's soundness.

## What the check proves

Our own legal captures reveal the captured enemy types. Original non-pawns must
remain either alive or in that capture ledger. Bishops also retain their square
color. An additional knight, rook, queen or same-color bishop requires a promoted
pawn. Live and captured pawns, plus the minimum required promotions, cannot exceed
eight. Each promotion requires at least five moves by that pawn from its starting
square, providing another necessary bound on very early positions.

These constraints do not reconstruct hidden actions, castling rights, en passant
history, prior visibility constraints, or complete reachability. A passing
placement remains an approximate proposal, never a certified Misty belief state.

## Method and audit

Before inference, the protocol selected 16 training families by a fixed hash,
one game each, without looking at outcomes. It used both private perspectives,
four fixed post-opening contexts each, all four unchanged selected models and
64 fresh draws per context. No validation/test replay, optimization or new game
was used. CPU execution was deliberately local with one Torch thread and the
compute lock; these are not Linux/arena strength results.

Qualification accepted all 1,287 allocations of eight pawn identities among
remaining pawns and five promotion categories, plus 2,574 living/captured splits.
Nine negative controls and 66 private events covering promotion, en passant,
castling and bishop capture passed. Private facts are invariant to hidden-board
and opponent-action redaction and to future-prefix truncation. All **1,464 actual
nonterminal enemy placements** in the selected games passed.

An independent reviewer reconstructed the capture ledger without the new tracker
and expressed feasibility as conservation of original piece identities. It
agreed on **all 32,768 saved proposals**. It drew no additional samples.
The diagnostic completed in 13.1 seconds; this is aggregate workload time, not
an arena per-move latency claim. The parent prediction study remains failed.

Artifacts:

- `benchmarks/plans/local-joint-belief-inventory-diagnostic-2026-11-13-v1.json`
- `results/local-joint-belief-inventory-diagnostic-2026-11-13-v1/`
- `benchmarks/plans/local-joint-belief-inventory-review-2026-11-13-v1.json`
- `results/local-joint-belief-inventory-review-2026-11-13-v1/review.json`

## Next bounded question

Can a decoder enforce this inventory during construction and still produce 64
current-observation-consistent proposals within the registered 250 ms CPU budget?
Simple rejection is an explicit comparator, but six/eight existing contexts
returned no valid sample from 64 attempts, so merely filtering may leave no roots.

The proposed implementation should carry the private capture counts and already
assigned types through decoding. A token is allowed only if the remaining squares
can complete a valid inventory, accounting for visible future pieces, bishop
colors, pawn back ranks and private occupancy facts. A complete feasible endpoint
must exist before accepting a prefix. Never relax facts or fabricate a board on
deadline; report refusal and retain the caller's already completed decision.

Before any model integration, a separately frozen engineering protocol must
compare unconstrained proposals, capped rejection and this decoder on unused
training families. Require soundness for actual positions, exact small-state
completion checks, current-observation consistency, finite autoregressive
likelihoods and the full-prefix latency bound. Prefix-wise renormalization changes
the proposal distribution; it is not automatically the old model conditioned on
global feasibility. A later fresh grouped prediction study is still required.

No successor fit, playing integration, default change or arena upload was started.
