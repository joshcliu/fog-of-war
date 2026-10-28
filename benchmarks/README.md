# Experiments and benchmark organization

Each experiment separates **mechanism correctness**, **clock safety**, and
**playing strength**. Improving one does not prove improvement in the others.
The source and evidence of failed ideas remain part of the project.

## Layout

- `plans/*.json`: preregistered hypotheses, seeds, limits and gates. Read before running.
- `<idea>/`: isolated patches/builders, native headers/probes, diagnostics and audits.
- `run_*_study.py` / `run_*_screen.py`: stage orchestration; many use fixed output
  paths and automatically proceed after gates. They are not safe demo commands.
- `reference_match.py`, `simulate.py`: official-referee match execution and records.
- `compute_slot.py`: shared compute lock. Remote worker also locks deployed sources.
- `freeze.py`: records source/runtime identities for an immutable comparator.
- `studies/`: versioned evidence archives and their manifests.
- `../results/`: ignored raw output, restored evidence, frozen snapshots and live logs.

## Candidate families

| Directories | Question |
| --- | --- |
| `adaptive_depth/`, `time_management/` | Does deeper leaf evaluation or longer search help? |
| `coverage_value/` | Do broader action coverage or conservative values help? |
| `belief_retry/`, `belief_capture/`, `reliability_fixes/` | Are update failures reproduced and handled correctly? |
| `support_recovery/`, `incremental_recovery/`, `aux_recovery/` | Can preserved private history/support restore search? |
| `opponent_model/`, `modeled_belief_budget/`, `clock_breadth/` | Does a better/larger weighted belief reach useful search roots? |
| `anytime_search/`, `adaptive_search_time/` | Can interrupted search retain a usable policy and spend spare time? |
| `capture_history/` | Can a narrowly justified inference improve fallback king safety? |
| `residual_attacker/`, `../research/attacker/`, `../research/residual_attacker/` | Can a learned attacking policy improve the incumbent? |
| `belief_preservation/` | Can exact support or saved deferred parents avoid pruning damage? |

Older root-budget, hidden-threat, learned-leaf and arena analyses use standalone
scripts beside these directories. Their reports are indexed in [docs](../docs/README.md).
Candidates sharing code are not necessarily cumulative: inspect each builder's
parent and protocol flags. Current exact/backlog storage arms are independent.

## Selection and reporting

Use the frozen Linux Adaptive for Linux comparisons and preserve the original Mac
reference separately. Normal strength clocks are 180+2 with one timed lane.
Short-clock safety results, fixed-work diagnostics and round-capped training are
labelled separately. Bot decisions get private evidence only; truth may be joined
after inference for audits.

1. Pass the experiment's engineering, default-off parity and diagnostic gates.
2. Pass its prescribed safety games with clean clocks and no forfeits.
3. Complete all eligible **24-game balanced-color screens**. At least **15 points**,
   zero forfeits on either side and clean provenance/clocks permit selection of at
   most one candidate. Wins are one point, draws half a point.
4. Freeze that candidate for **100 fresh confirmation games**. Require at least
   60% points and a paired 95% interval lower bound above 50%.
5. Preregister independent replication and tests against other opponents before
   proposing any default change.

No early selection from partial scores, replacement seeds, silent retries,
parameter changes during confirmation, or promotion from a small screen.
Infrastructure errors are preserved and reviewed. A targeted mechanism result
must be distinguished from general tournament strength.

Source and compute locks prevent changing the executable under a timed study.
Timed parallel calibration failed; validated fixed-work parallel diagnostics
have a separate, bounded authorization. See [development](../docs/development.md).
