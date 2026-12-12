# Provisional submission v1

The user selected the unchanged all-game resolving Misty candidate as the first
submission candidate on November 2. It scored 18.5/24 against frozen Linux
Adaptive, and the user later stopped its confirmation after the balanced first20 games
scored16/20 (15W/2D/3L). An already-running draw is retained: all21games scored
16.5points. Both sets had zero forfeits. The original100-game confirmation remains incomplete;
this designation does not establish general tournament superiority or satisfy
the research promotion criteria.

The selected identity is recorded in
`results/submission-v1/candidate.json`. Its frozen installation manifest SHA256 is
`d9fab6758897448d4436acc430f48dc1781f948111c488da1cc7b81cc40aa93f`.
The exact flags are `--bounded --king-guard --deadline-contract
--coalesced-kluss --resolve-throughout`. Keep the user-stopped confirmation stopped. The separate20-game checks against
auxiliary recovery and earlier bounded Misty are running.
No package has been generated, tested in the arena runtime, or uploaded.

## Packaging preparation

`results/submission-v1/package-plan.json` records a hash-pinned allowlist of 65
engine, native binary, controller, opening-book and source files. It is an
inventory plan, not a complete distributable bundle. The ordinary `make package`
target packages the early Python heuristic bot; it must not be used for this v1.

Preserve the tested Python controller and Rust shared library byte for byte.
Use a small relocatable launcher to set import paths and the Stockfish location,
provide a fresh random seed when no development seed is supplied, and invoke the
same frozen adapter with all five flags. Avoid relying on Sketch5 paths, editable
installs, repository state, credentials, or external downloads. Keep seed control
for package parity checks. Include the opening book, native dependencies,
corresponding sources and upstream notices. A source rebuild creates a different
binary and must be recorded and validated as such.

## Runtime gaps to resolve

The current [official starter](https://www.mit.edu/~6.7980/fow/starter/starter.zip),
retrieved November 2, specifies Python 3.14.8, NumPy 2.3.5, Linux amd64, two
physical cores/four hardware threads, 4 GiB per bot and a 15-second initialization
limit. ZIP limits are 128 MiB compressed, 512 MiB expanded and 10,000 entries.
Builds and games have no network access. The retrieved README and its digest are
preserved beside the package plan.

Three differences need direct checks before deployment:

- The tested requirements pin NumPy 2.4.6; the arena supplies 2.3.5. Inventory the
  actual installed version, then bundle the tested dependency if needed. Do not
  quietly substitute the arena version and call it the exact tested runtime.
- Our native extension was built with Rust 1.87.0; the course compiler is 1.85.1.
  Copying the tested Linux extension avoids an unnecessary rebuild, but its
  CPython ABI, shared-library dependencies and CPU compatibility still need
  verification. Stockfish uses AVX2 and needs the same portability checks.
- The research worker's 8 GiB address-space limit is not the arena's 4 GiB memory
  limit. Measure the complete bot process tree and RAM-backed files. Existing
  `virtualBytes` checks alone do not establish arena memory compliance.

Current confirmation also disables transparent huge pages for the bot processes.
Verify this process-local operation under gVisor and check that Stockfish
inherits it. An unsupported `prctl` must be reported as a deployment difference;
do not silently remove the setting or alter the confirmation.

## Validation sequence

After the opponent study releases its compute/source locks, export and rehash the
frozen runtime, check dependency closure and licenses, then produce the ZIP from
the explicit allowlist. Check the entrypoint outside the repository with network
disabled and without a development `PYTHONPATH` or virtual environment. Confirm
that the exact selected native library and evaluator load.

Run startup, protocol and pause/resume checks, then a full smoke game in each
color using the official referee, 180+2 clocks and separate unused smoke seeds.
Measure initialization, process count, memory and writable-file growth. These
are deployment tests, not added strength results. A smoke test on Sketch5 is
not itself proof of gVisor compatibility; preserve that distinction in the
package readiness record.

No engine, build or match was run during this preparation. The selected bot
remains provisional until these checks pass. Upload/activation is a separate
explicit action; no arena or research default was changed.

## Static input audit — November3UTC

The [read-only packaging audit](../results/submission-v1/static-input-audit-2026-11-03.json)
passed: all65inventory hashes agree with the frozen candidate/runtime manifests,
the five explicitly imported repository modules are present, and the generated
deadline/coalesced runtime reconstructs byte for byte to its recorded hash.
This executes no engine and establishes neither installed dependency closure nor
ABI, memory or sandbox compatibility. The subsequent metadata inventory below
confirmed the installed NumPy version. The current opponent study and its
source/compute locks are unaffected.

## Installed metadata inventory — November3UTC

The read-only [server inventory](../results/submission-v1/runtime-metadata-2026-11-03.json)
confirmed CPython3.14.0 in the tested virtual environment and distribution
metadata for NumPy2.4.6, chess1.11.2 and the cp314 Linux native extension. It read
28,500bytes of metadata and listed file sizes, without importing native libraries
or running bots. NumPy and its bundled libraries occupy about54MiB uncompressed.
The original native Python package contains an `__init__.py` that re-exports its
compiled submodule; preserve that package layout rather than flattening it.

The [dependency supplement](../results/submission-v1/dependency-supplement-2026-11-03.json)
records903additional payload files totaling56,909,779bytes, plus the proposed
location of the unchanged native extension. It preserves the earlier65-file
inventory instead of rewriting its audited hashes. Full payload hashing,
distribution metadata/licenses and corresponding Stockfish sources still need
completion under the compute lock. Metadata alone does not validate importing
the extension under the arena’s CPython3.14.8 or its shared-library, CPU, memory
and sandbox compatibility. No package or runtime change has been deployed.

## Bootstrap template — November3UTC

A [relocatable launcher](../submission/misty_v1/launch.py) and
[shell entrypoint](../submission/misty_v1/run.sh) are prepared. They are templates
without runtime payloads, not an upload-ready bundle. Python isolation keeps
global dependencies out, the original THP launcher is retained, and the exact
five candidate flags are fixed. No engine/controller file is changed.
The [preparation record](../results/submission-v1/bootstrap-plan-2026-11-03.json)
records their hashes and pending checks. Only syntax was inspected locally;
execution, parity, memory and compatibility checks wait for the opponent study.

## Export preparation — November 3 UTC

The [export protocol](../benchmarks/plans/sketch5-misty-v1-export-2026-11-03-v1.json)
and [exporter](../benchmarks/misty_submission/export.py) are prepared locally.
They have not been uploaded or executed. Export requires the opponent worker
to have finished and both complete 20-game comparisons to pass their provisional
selection rule, followed by review of the full attempt ledger.

The [expanded metadata inventory](../results/submission-v1/export-runtime-inventory-2026-11-03.json)
records hashes for 85 Stockfish source/notices files and the installed public
dependency metadata and license files. It excludes installation receipts such as
`direct_url.json` and `RECORD`, which can contain build-host paths. Runtime
payloads will be copied and rehashed under the compute/source locks; dependency
payload hashing, ZIP generation and all execution checks are still pending.

Export creates an explicitly unvalidated ZIP and checks its member list, hashes,
CRC and size limits. It does not execute the bot, change its policy, upload it,
or establish arena compatibility. The unchanged opponent study continues first.

## Sandbox source review — November 3 UTC

Upstream gVisor currently returns `EINVAL` for both THP-control operations used
by the strict research launcher. That launcher propagates the error, so the
draft bootstrap would fail on this implementation before bot initialization.
This is a source-based deployment concern; the course's exact sandbox version
has not been tested. See [gVisor's implementation](https://github.com/google/gvisor/blob/master/pkg/sentry/syscalls/linux/sys_prctl.go#L330-L348)
and the [recorded review](../results/submission-v1/gvisor-thp-source-review-2026-11-03.json).

Keep the current Sketch5 evaluation and strict Linux export unchanged. After the
timed cohort releases its locks, probe the deployment environment. Supporting a
sandbox without these controls requires an explicit, separately validated
bootstrap profile; it cannot claim that THP was disabled or inherit the native
Linux timing guarantee. No silent policy relaxation or upload is approved by
this finding. Runtime parity, startup, memory and clock checks remain required.

The separate [deployment bootstrap draft](../submission/misty_v1_compatible/launch.py)
now implements that explicit profile. Its initial THP query may return `EINVAL`;
only that case is accepted, with an unsupported state recorded rather than a
claim that THP is disabled. Other errors and failed setting/verification remain
fatal. The strict launcher and frozen engine are unchanged.

The [bounded check protocol](../benchmarks/plans/sketch5-misty-v1-bootstrap-checks-2026-11-03-v1.json)
registers twelve injected capability/error cases, fixed-flag checks and a native
child/exec inheritance probe. Source syntax was inspected locally; none of these
checks has run or been uploaded. They wait for the opponent study to terminate
and release both locks. Even if they pass, actual sandbox and full packaged-bot
tests remain necessary. No export currently substitutes this draft for the
strict bootstrap.

The [read-only capability inventory](../results/submission-v1/deployment-capabilities-2026-11-03.json)
found Docker, `unshare`, `readelf` and `ldd` executables on Sketch5, but no
standalone `runsc` in the checked tool paths. User namespaces are enabled in the
read kernel settings. No tool or container was executed, and daemon access or
an installed Docker gVisor runtime has not been verified. These findings do not
establish that an exact course sandbox is available for local validation.
