# Fogitos diagnostic checkpoint, November 7

The user explicitly authorized uploading the newest tested bot and requested
detailed diagnostics. The prepared checkpoint is **combined correctness + fog
EP serialization repair + Idle Budget + catastrophe shortcut**. It preserves
the tested native library, evaluator, belief capacity, root count and timing.
Unfinished forced-event fusion and failed terminal/sampling/recovery experiments
are excluded. Repository defaults and historical artifacts remain unchanged.

The shortcut scored 16.5/24 against its repaired parent, with zero forfeits.
The complete five-opponent cohort scored 16/24 against Linux Adaptive,
14.5/24 against auxiliary recovery, 13.5/24 against opening Misty, 12/24 against
Resolve and 14.5/24 against Idle Budget. This is a provisional deployment
checkpoint; the broader strength goal remains unmet.

## Artifact and readiness

- Archive: `dist/fogitos-v5.zip`.
- SHA-256: `55b47361933f97323906b4242aed4f0ecff2d9b566791ee57a8a77670d2dc62d`.
- Local preparation: `results/macos-fogitos-v5-release-2026-11-07-v3/gate.json`.
- Linux protocol: `benchmarks/plans/sketch5-fogitos-v5-release-2026-11-07-v1.json`.
- Intended remote job: `sketch5-fogitos-v5-release-2026-11-07-v1`.

**Linux and arena validation passed; active as arena v4 on November 8.** After the user reconnected, job
`sketch5-fogitos-v5-release-2026-11-07-v1` completed with exit code 0 at
22:26:48 UTC. The Linux archive is byte-identical to the prepared local ZIP.
EP/error-containment regressions, all 12 bootstrap branches, both fresh
source/package policy fingerprints and both 180+2 deployment games passed.
The package won both smoke games against the official baseline, without
forfeits, clock violations or dropped logging records. These are release
checks, not a new strength screen. Maximum measured per-turn logging time
was 1.10 ms over 29 decisions. See the Linux `gate.json` and
`terminal-release-audit.json` in the registered output directory.

On November 8 browser access was restored. Codex uploaded the exact hash above
in a fresh Chrome window, waited for the official build and protocol checks,
then activated the validated version under the user's existing authorization.
The arena assigns **v4**; **v5 is only the local archive label**. At activation
the page showed Playing: v4 and zero v4 rated games. Already assigned v3 games
may still finish. Repository defaults remain unchanged.

Evidence: `results/arena-fogitos-v4-submission-2026-11-08/release.json`,
`activation-evidence.txt`, `activated.png` and the visible validation-log tail.
The earlier browser-blocked status below is historical and has been resolved.

## What the logs contain

`FOWTRACE` records go to private stderr. A pre-turn marker identifies the last
started turn even if the bot crashes during computation. Completed records
include the seed, private observations, legal chosen action and decision source,
retained and pending world counts, completion/truncation, dropped continuations,
enumeration work, Idle Budget recovery, search roots, root policy, iterations,
tree size, guard inputs/outputs/completion, sampled king risk and values,
checkpoint retention, clocks and evaluator process errors/restarts.
Python exceptions remain visible; native fault handling is enabled.

Logging never enumerates, samples, evaluates or changes a move. It reads existing
telemetry after selection. The local replay-format checks passed on **5,830
decisions from all 120 games** without modifying their input data. Formatting
overhead was below 3 ms in the local checks; actual Linux turn overhead and
controller parity subsequently passed as recorded above.

The official referee limits stderr to 1 MiB, limits a line to 4,096 bytes, and
retains a rolling 16 KiB tail. Each turn therefore uses at most 2,000 bytes,
including its start marker, for at most 500 turns. A simulated 500-turn log
stayed under the cap. Records use independently decodable compressed JSON with
short field identifiers. Per-slice timing is summarized. When necessary,
nonfocused action tables and then excess root boards are explicitly omitted;
104/5,830 historical records needed some root truncation. Counts and a hash of
the full search-root list remain. Logs are detailed recent-turn diagnostics,
not a complete retained-belief dump or a guaranteed whole-game transcript.

Download the game's private stderr, then decode it locally:

```sh
python3 scripts/decode_arena_log.py /path/to/private-stderr.txt --output /path/to/decoded.json
```

The decoder preserves per-record omission indicators and reports malformed
records. A partial first line is expected when the arena tail cuts an older
record. Full ordinary JSONL metrics are still written locally by the bot;
the arena's private stderr is the accessible diagnostic channel.

V1 and V2 preparation artifacts were preserved. V2 compressed field names to
retain more roots; V3 bounded startup affinity metadata and made the shortcut
flag explicit in the manifest. These are logging/packaging revisions, not
rerolled games or policy tuning.


## Reconnection and Linux execution

The user reconnected and renewed the browser request. Sketch5 was verified
idle; the registered release job was dispatched once as
`sketch5-fogitos-v5-release-2026-11-07-v1`, PID173701. Source upload verified164
files. Linux reproduced the exact local ZIP hash, passed the EP/containment
regressions, and passed both fresh source/package policy fingerprints including
RNG state, sampled roots and native/solver identity. Deployment games follow.
The browser runtime still rejected access after a fresh Node session with
“Local browser use is disabled in Work settings”; no window could be created.
No arena upload or activation has occurred at this checkpoint.

Final terminal audit: both deployment games and exact archive identity passed.
The user-requested new browser window remains blocked before creation by the
Work browser-use setting; no further compute or package changes are needed.
