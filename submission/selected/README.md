# Selected Fogitos submission

The active arena v7 and current research incumbent is [Fogitos Tactical 32](../../dist/fogitos-v7-tactical32.zip). Use the [current selection record](current.json) for its match evidence and release status.

## November 13 historical selection

Rechecked November 13 at 20:21 UTC against the completed experiment ledger and
the original validated package hash. The submission recipe is unchanged. Fresh
root-weighting qualification failed its two-model gate, so no learned prior is
included. The subsequent marginal-model foundation was repaired and qualified;
its two fixed development fits then failed their prediction gates. Neither was
added to the bot. See `docs/root-marginal-development-results-2026-11-13.md`.

Use `dist/fogitos-selected-2026-11-13.zip`. This is the exact previously validated
combined Misty checkpoint: all-game resolving, Idle Budget, combined solver
correctness repairs, fog en-passant repair, catastrophe short-circuit, bounded
deadlines and private diagnostics.

**It has the same decision policy and bytes as local Fogitos v5 / active arena
v4.** This handoff does not introduce an untested combination or claim a new
strength gain. Reuploading it is unnecessary while that version is active.

SHA-256: `55b47361933f97323906b4242aed4f0ecff2d9b566791ee57a8a77670d2dc62d`.

The ZIP has `run.sh` at its root and includes Linux binaries, corresponding
source, dependencies and notices. It requires Linux CPython 3.14; do not execute
the Linux payload on macOS. Historical local Mac builds remain separate.

Read `docs/submission-composition-2026-11-13.md` for the inclusion/exclusion
ledger, scores and limitations. `selection.json` records the exact artifact.
Fresh population validation completed under
`results/sketch5-submission-composition-2026-11-13-v1`: 14/24 against Resolve,
11/24 against Idle Budget and 11/24 against auxiliary recovery. All 78 games,
including six safety games, were free of forfeits and passed independent replay
and provenance review. No matchup met the 15/24 strength threshold. This is a
verified checkpoint, not a newly stronger bot. Repository defaults are unchanged.

The latest recovery addition is excluded after its completed 100-game
confirmation: 48.5/100, zero forfeits, paired 95% interval 39–57.5%.
See `docs/recovery-confirmation-results-2026-11-13.md`. Its earlier 15.5/24 screen
does not supersede that result. The selected archive has not changed.

The spatial belief model is also excluded after its completed development
comparison: both seeds worsened log loss against the budget-only control and
failed the required piece-location scores. Independent integrity review passed;
no model was added. See `docs/spatial-belief-development-results-2026-11-13.md`.

Private arena stderr is decoded with `scripts/decode_arena_log.py`; it contains
a rolling tail, not necessarily the entire game. No team token belongs in this
package or its logs.

The final handoff recheck verified every one of the 1,096 manifest files, ZIP
CRC, safe paths, executable launcher and archive limits without changing any
bytes. Its receipt is
`results/submission-composition-2026-11-13/final-handoff-integrity.json`.
The embedded manifest records build-time validation flags; the completed runtime
and population reviews linked above are the later validation evidence.
