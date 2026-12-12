# Research and results

The [report](../output/pdf/fogitos-report.pdf) follows arena versions v1–v15. The last recorded arena change restored v14 (RC17, both colors) on December 11. The [release index](../releases/README.md) maps arena names to package names.

| Question | Evidence |
| --- | --- |
| Which experiments motivated the early releases? | [Dated research log through November](research-log-through-november.md), [original project dashboard](history/research-home-through-november.md), and [study protocols](../benchmarks/plans/) |
| How did successive candidates allocate time, update beliefs, and select moves? | [Arena-route studies](../benchmarks/arena_route/), [clock research plan](../benchmarks/arena_route/CLOCK_RESEARCH_PLAN.md), and [November 30 cross-check](../benchmarks/arena_route/SESSION_LOG_2026-11-30-review.md) |
| What happened with the opening lines, fresh roots, KL, and learned evaluation? | [December research notebook](../benchmarks/arena_route/GREEK_GIFT_TALK.md) and [hidden-defender replay audit](../results/arena-route/v15-defender-replay-20261211/report.md) |
| Which data backs a figure or claim in the report? | [Author evidence index](../report/evidence.md), [game corpus](../data/quality-games-2026-11-23/README.md), and [release receipts](../releases/README.md) |
| Which ideas remained proposals or stayed off the arena? | [Experimental index](../experimental/README.md) |

### Downloadable evidence

The checkout includes the records cited by the report and the small-file snapshot from October. The [historical archive guide](artifacts.md) explains the October restore process.

The [December study records](https://github.com/joshcliu/fog-of-war/releases/download/course-archive-2026-12/study-records.tar.gz) include local research source snapshots, experiment outcomes, failures, and available match ledgers. Paths start with `results/`; unpack into a fresh directory to inspect them. Repeated files share storage in the tar archive. Intermediate executables, raw engine logs, and per-file records larger than 4 MiB are outside this archive. Historical notes sometimes refer to those local paths.

The [GitHub archive](https://github.com/joshcliu/fog-of-war/releases/tag/course-archive-2026-12) also holds the submitted Linux packages and downloadable game datasets. The two strict cohorts contain 14,965 local games and 8,648 public arena games. Earlier opponents and unverified RL histories have their own files.

The study archive contains 76,743 outcome and ledger files and 105,243 source files and build inputs, with 76,506 distinct file contents. The [public collection snapshots](https://github.com/joshcliu/fog-of-war/releases/download/course-archive-2026-12/public-arena-collections.tar.gz) preserve the collected public replay JSON and selection metadata. Private arena stderr and host credentials stay local.
