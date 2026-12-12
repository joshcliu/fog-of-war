# Hidden captor locations: local mechanism and continuation study

The new opt-in emergency rule passed its preregistered historical gate and local
controller integration. Compared with the king-shield parent, it avoided three
additional immediate king captures in three validation histories, with no new
immediate exposures. Branching simulations showed two kings surviving the entire
12-ply continuation where the parent lost immediately, but three other losses
were merely delayed. This is not a full-game strength result or belief recovery.

## What the policy knows

After an opponent's normal capture of one of our non-pawns, an enemy must occupy
the captured piece's square. Visibility can hide its type and origin without
removing that location fact. The earlier scorer discarded this information.

`benchmarks/misty_hidden_captor/policy.py` uses only the previous and current
private observation, the observer's side/turn, and the unchanged legal actions:

1. Require exactly one vanished own non-pawn/non-king after an opponent turn,
   with no changed surviving own pieces and a still-hidden capture square.
2. Enumerate possible visible or unknown enemy origins and types consistent with
   capture geometry, known blockers and unchanged commonly observed squares.
   Pawn promotion produces a set of possible promoted types. Pawn **victims**
   are excluded, because en passant can place the captor elsewhere.
3. Preserve the complete possible-type set. The location is certain; the type
   generally is not. There is no probability estimate or synthetic full board.
4. Run the unchanged king-shield private emergency policy first. If its selected
   move allows an immediate attack from any compatible captor type, choose the
   parent-ranked legal alternative allowing none, with no worse visible-danger
   tiers. Preserve visible king capture. If there is no suitable alternative or
   computation expires, retain the completed parent choice.

This attack union is conservative: unknown intervening squares might block a
slider, and some compatible types may be unlikely. The rule may therefore give
up a capture, promotion or attacking opportunity. It is not a calibrated risk
threshold or a claim of full king safety. Facts expire before the next observation
or own move. Main belief state, healthy search and official legal moves are unchanged.

## Historical mechanism gate

Protocol: `benchmarks/plans/macos-misty-hidden-captor-2026-11-03-v2.json`.
Output: `results/macos-misty-hidden-captor-2026-11-03-v2`.

The V1 check run stopped on an invalid synthetic en-passant fixture: a black pawn
was mistakenly asked to move upward. The official referee rejected it. V2 fixes
only that fixture to d4xe3 after e2-e4 and uses a fresh generated-test seed. The
candidate, historical inputs and efficacy threshold were unchanged; V1 remains
preserved. No historical decision batch had run in V1.

V2 checked 5,417 generated official-rule transitions, including 713 inferred
capture facts. Every inferred location was correct and every type set contained
the actual captor type. Targeted tests checked hidden queen capture, promotion,
en-passant exclusion, default-off parity and deadline retention. In the concrete
queen regression, the parent plays h5-h4 and immediately loses Kg8 to Qe8; the new
policy chooses Kg8-h7 without being told that the captor is a queen.

All 208 historical private streams and 356 recorded emergency decisions were
included. Decisions were sealed before a separate process inspected referee
truth. All 421 inferred historical locations were correct, with zero exclusions
of the actual type. Maximum complete policy time was 2.52 ms under the shared
20 ms allowance.

| Group | Inferred facts | Emergency decisions | Changed moves | Immediate exposures, parent → candidate | Additional avoidances | New exposures |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 108 development histories | 200 | 132 | 1 | 7 → 6 | 1 | 0 |
| 100 validation histories | 221 | 224 | 7 | 13 → 10 | 3 | 0 |

Validation examples:

- **81003White, ply 54:** infer an enemy at a1 after a hidden capture; replace
  b5-a6 with Kg1-g2. The post-decision audit reveals Qa1-g1 as the immediate threat.
- **81025White, ply 76:** the same hidden a1 location makes Kg1-f2 preferable to
  a6-b7; this avoids the immediate Qa1-g1 capture.
- **81042White, ply 60:** the hidden captor is at c1; Kg1-g2 avoids the immediate
  Qc1-g1 capture that follows the parent's Ne5-g6.

The development correction is 1642107Black, ply 49: Kg8-h7 avoids the hidden
Qd8-g8 threat. Four other validation changes avoided no actual immediate attack;
their longer-term cost is unknown. These are reused historical sources for a new
structural hypothesis, not untouched prospective data or independent tournament
wins. Passing this gate authorized controller diagnostics only.

## Full-controller and branching diagnostics

Protocol: `benchmarks/plans/macos-misty-hidden-captor-integration-2026-11-03-v1.json`.
Output: `results/macos-misty-hidden-captor-integration-2026-11-03-v1`.

All 24 registered subprocess attempts passed on their first integration run:
structural isolation, default-off delegation, three exact healthy-search
fingerprints, both search and final-commit deadline retention, 16 branching
continuations, and two official-referee wire checks. The independent adapter
uses `--hidden-captor` on top of the explicitly enabled king-shield parent; it
rejects unregistered evidence-guard/shadow combinations. No parent file changed.

Continuations inject an empty native support once at each historical anchor,
then run the real controller through divergent observations and own moves.
The opponent uses only its own private observations with the existing emergency
heuristic and seeded equal-score ties. These are engineering simulations, not
naturally occurring depletion estimates or full strength games.

| Anchor | King-shield parent | Hidden-captor candidate |
| --- | --- | --- |
| 1652107Black, ply 61 | King captured after 4 plies | King captured after 8 plies |
| 81007Black, ply 57 | Captures opposing king after 5 plies | Same |
| 81016Black, ply 85 | King captured on ply 12 of continuation | Same |
| 81050White, ply 56 | Both kings alive at 12-ply cap | Same |
| 1642107Black, ply 49 | King captured after 2 plies | Both kings alive at cap |
| 81003White, ply 54 | King captured after 2 plies | King captured after 10 plies |
| 81025White, ply 76 | King captured after 2 plies | King captured after 6 plies |
| 81042White, ply 60 | King captured after 2 plies | Both kings alive at cap |

Raw rollout-2 reports label the stop as `bounded continuation` because the capture
occurs on the last allowed ply, before the next loop-top terminal check. Both
`ownKingSurvived` fields and final boards correctly show king loss. The table uses
those authoritative fields; raw files are preserved without a rerun. This display
limitation does not change the legality, expiry or controller-integration checks.

The 16 continuations contain 60 emergency decisions, maximum 1.52 ms each. The
two wire checks add 24 ordinary decisions. All jobs held `compute_slot`, ran at
nice 10 and stayed below the 6 GiB process-tree watchdog; largest observed tree
was approximately 1.05 GB. Completion reverified 325 mechanism file hashes,
63 integration file hashes, and the original native/Stockfish binaries.

## What still fails, and the next bounded question

The candidate is not a durable escape policy. In 1652107Black it correctly steps
away from Qe8, but subsequently loses to the queen after another capture. The
prototype intentionally ignores pawn victims, which limits coverage.

81025White is more informative. After the hidden queen captures on e5, our king
stays on f2. Black then moves a **different, visible rook** from e3 to e2. The
one-turn fact expires, so the emergency policy plays Kf2xe2 and loses to Qe5xe2.
That expiry discarded valid information: the observed rook move proves the
queen stayed on e5. A possible next hypothesis is to preserve the location only
when a different known enemy non-castling piece is proven to have moved.

This should be a strict partial-knowledge ledger, not an assumption that hidden
pieces remain stationary. Ambiguous opponent transitions must invalidate or
weaken the fact. Castling can move two pieces and needs explicit exclusion;
own captures, promotions and en passant need separate rules. The proposal is
not implemented or validated in this study. The subsequent
[location-memory study](location-memory-local-research-2026-11-03.md) corrected
the original pawn/rook misreading, repaired that branch, but failed its broader
historical efficacy gate. Broader uncertain reachable regions are a different hypothesis.

## Linux preparation and current status

Registered Linux preflight:
`benchmarks/plans/sketch5-misty-fallback-knowledge-preflight-2026-11-03-v1.json`.
Runner: `benchmarks/misty_hidden_captor/linux_preflight.py`.
It checks both locally validated shield/captor policies against the pinned Linux
idle-budget search, with fresh seeds and unchanged CPU affinity, memory and host
admission limits. It launches no games; safety/screens require a separate protocol.
The earlier unlaunched resilience cohorts are preserved rather than silently
modified. No source was uploaded and no new Linux job was dispatched.

Sketch5's authenticated connection works, but at 22:45 UTC load1 was 355.69 and
CPU pressure avg10 17.05%, still above the 192/10% limits. The latest job-status
snapshot at 22:35 UTC had no live research worker. All local jobs are terminal.
Both automations and user-stopped runs remain stopped. Defaults are unchanged.

Audit: `results/misty-hidden-captor-review-2026-11-03/completion.json`.
The full ≥18/24 Linux opponent-suite goal is active and unverified.
