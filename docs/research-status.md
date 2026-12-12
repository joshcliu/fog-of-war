# Research and results

The [report](../output/pdf/fogitos-report.pdf) follows arena versions v1–v15. The last recorded arena change restored v14 (RC17, both colors) on December 11. The [release index](../releases/README.md) maps arena names to package names.

| Question | Evidence |
| --- | --- |
| Which experiments motivated the early releases? | [Dated research log through November](research-log-through-november.md), [original project dashboard](history/research-home-through-november.md), and [study protocols](../benchmarks/plans/) |
| How did successive candidates allocate time, update beliefs, and select moves? | [Arena-route studies](../benchmarks/arena_route/), [clock research plan](../benchmarks/arena_route/CLOCK_RESEARCH_PLAN.md), and [November 30 cross-check](../benchmarks/arena_route/SESSION_LOG_2026-11-30-review.md) |
| What happened with the opening lines, fresh roots, KL, and learned evaluation? | [December research notebook](../benchmarks/arena_route/GREEK_GIFT_TALK.md) and [hidden-defender replay audit](../results/arena-route/v15-defender-replay-20261211/report.md) |
| Which data backs a figure or claim in the report? | [Author evidence index](../report/evidence.md), [game corpus](../data/quality-games-2026-11-23/README.md), and [release receipts](../releases/README.md) |
| Which ideas remained proposals or stayed off the arena? | [Experimental index](../experimental/README.md) |

### Evidence and datasets

The checkout includes the records cited by the report and the small-file snapshot from October. The [archive guide](artifacts.md) explains how to restore the October evidence. The December reports, protocols, match summaries cited in the paper, and collector scripts can be browsed in Git.

The [release downloads](https://github.com/joshcliu/fog-of-war/releases/tag/course-archive-2026-12) contain the public Linux checkpoints and the report. The full working archive, raw replay caches, and downloadable training and evaluation datasets are held separately in an unpublished draft. Historical notes give the local paths used for those files.

The [dataset card](../data/quality-games-2026-11-23/README.md) records 14,965 eligible local games and 8,648 normalized public arena games. Earlier opponents and RL histories without verified release lineage were counted separately.
