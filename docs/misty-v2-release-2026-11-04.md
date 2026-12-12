# Misty v2 RC1 — release record

This is a relocatable release of **frozen Misty Idle Budget**, the candidate that
scored 19/24 against Linux Adaptive and 15/24 against all-game-resolving Misty v1.
The search policy, native engine, evaluator, limits and flags are unchanged.
The new launcher bundles dependencies and preserves the runtime isolation of the
earlier submission work. This is not a strength improvement over Idle Budget.

## Included policy

- Resolving throughout the game, with the existing king/material safeguards.
- At most 262,144 retained belief worlds, 32 search roots and 8,192 search nodes.
- Existing clock-dependent turn allowance, capped at five seconds.
- Deadline handling that retains completed decisions.
- Idle-time continuation of unfinished, empty belief updates, retaining a
  one-second search reserve. A completed empty belief still needs the existing
  emergency policy; this feature does not reconstruct discarded histories.

New timing schedules, wider/deeper search, additional guards and weighted sampling
are excluded because their completed experiments did not establish stronger play.
The user has additionally requested solver correctness fixes. First-information-set
initialization is now implemented and preregistered alone and with the existing
reach/castling corrections; its tests and games are separate from this archive.

## Artifact and completed checks

- Archive: `results/sketch5-misty-v2-export-2026-11-04-v1/misty-v2-rc1-unvalidated.zip`.
- SHA-256: `0bf4a6bd84c666b23ce807edf4833c0897460cf9caa9547b93a251be88ec9a9d`.
- Compressed: 94,412,010 bytes; expanded: 174,824,136 bytes; 1,089 entries.
- Allowlisted export, archive structure and CRC checks passed.
- Twelve bootstrap/error-handling cases passed.
- Isolated imports passed using bundled dependencies, without research-checkout
  imports or installation from the network.
- Two complete 180+2 games against the official baseline passed, one per color;
  both wins, zero emergency decisions and no protocol/clock failures.
- Candidate startup: 1.609 seconds as Black and 1.267 seconds as White.
- Sampled whole-job peak RSS: 398,327,808 and 441,425,920 bytes. This sampling is
  not an emulation of the arena's memory accounting.

Those games are deployment checks, not stronger-opponent performance evidence.
The preflight completed with exit code zero and the worker was verified absent.
Closed evidence: [release gate](../results/sketch5-misty-v2-release-preflight-2026-11-04-v1/gate.json).

## Remaining validation

The independent archive audit and exact source/package fixed-work parity check
passed under
[the parity protocol](../benchmarks/plans/sketch5-misty-v2-parity-2026-11-04-v1.json).
Its initial source transfer was interrupted by an SSH disconnect before job
dispatch. No diagnostic seed ran in that attempt. After the user reconnected,
remote status confirmed no live worker and no parity job; the transfer resumed.
Both fresh diagnostic seeds matched exactly across source and relocated package,
and every archive member matched the frozen manifest. The parity worker completed
with exit code zero and was verified absent. This is package integrity evidence.

Native Linux checks used the frozen CPython 3.14.0 runtime. The official starter
README retrieved November 4 specifies CPython 3.14.8 and a gVisor sandbox. Neither
the exact interpreter build nor the real sandbox has been exercised here. The
archive stays labelled `unvalidated` until this distinction is resolved.

The user-requested correctness cohort will compare two isolated repair builds
against this frozen policy after regression and safety gates. The separate
[V3 protocol](../benchmarks/plans/sketch5-misty-seed-once-2026-11-04-v3.json) permits
at most one exploratory selection after both 24-game screens; it changes no
default and launches no confirmation automatically.

The active research goal retains the existing
[five-opponent roster](../benchmarks/plans/sketch5-misty-validation-roster-2026-11-03-v1.json):
frozen Linux Adaptive, the 58/100 auxiliary-recovery bot, earlier bounded Misty,
all-game-resolving Misty v1 and Idle Budget. A selected candidate needs fresh
balanced-color games against every entry, with unchanged artifacts and flags;
the goal requires at least 18/24 against each. Its protocol must precede dispatch.
No such new strength cohort has been launched by this release preflight, and no
automatic confirmation follows it.

The research goal is active; the research default and both paused automations
are unchanged. Nothing has been uploaded or activated on the course website.
