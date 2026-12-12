# October 27 evidence archive

For the December checkpoint packages, datasets, and study records, see the [research guide](research-status.md).

This page documents the October handoff.
The source tree contains every experiment implementation and protocol. The
[handoff manifest](../benchmarks/studies/repository-handoff-2026-10-27.json) indexes
an exact-byte, content-deduplicated snapshot of the locally fetched research
artifacts. It covers successful, failed, stopped and incomplete studies; archived
progress must not be mistaken for live status or a passed gate.

## Restore and inspect

```sh
# Checks file/blob hashes; does not execute the archived code.
python3 scripts/research_archive.py check

# On a fresh checkout, restores evidence to its original results/... paths.
python3 scripts/research_archive.py restore

# Or restore into a separate scratch tree without touching existing results.
python3 scripts/research_archive.py restore --destination /tmp/fog-evidence

# Restore only the frozen Linux source tree, for example.
python3 scripts/research_archive.py restore \
  --prefix results/sketch5-2026-10-25/incumbent
```

Existing identical files are left alone. Any differing file stops restoration
before writes; there is no force/overwrite mode. Archive paths are confined to the
destination's `results/` tree. The tool follows no archived symlinks and runs no
commands from the evidence. Restore into a fresh location when comparing snapshots.

The main `.json.gz` holds the file index; companion numbered `.json.gz` chunks
hold exact base64-encoded blobs. The adjacent readable `.json` lists hashes,
sizes and exclusions. Keep all chunks together. Files are deduplicated by SHA256,
so repeated frozen sources are stored once. This is packaging integrity, not a
claim that every historical run passed a provenance or scientific gate.

## Included

- Frozen native/Python **source** snapshots, build/hash manifests, candidate patches.
- Preregistered run plans, summaries, completion reviews and partial progress.
- Local replay JSON, telemetry, training JSONL, private-history inputs and small
  diagnostic tables available in the fetched workspace.
- The coordinator snapshot, preserving selection decisions, failed gates and holds.
- Earlier packaged studies remain in `benchmarks/studies/` in their original formats.

The handoff deliberately records failures and aborted attempts. Do not pool
platforms, safety games, training games, diagnostic traces and strength screens.
Some files describe plans never launched. Missing files are not evidence of zero
failures or zero games.

## Excluded and how to recover them

| Artifact | Why outside this archive | Recovery |
| --- | --- | --- |
| Credentials, SSH settings, live job status | Private or immediately stale | Configure your own access; query the existing worker |
| Native executables/shared libraries and Stockfish | Machine-specific generated binaries | Existing frozen runtime on Sketch5, or a new recorded build from the archived source |
| Binary model checkpoints (`.pt`, `.onnx`) | Training artifacts, not source | Original Sketch5 study directory; verify against saved model hashes |
| Large files over 2 MiB, binary belief dumps, profiles | Bulky diagnostic data | Original local/Sketch5 artifact storage; exact exclusions are in the manifest |
| Virtual environments and caches | Rebuildable runtime | Pinned setup scripts and dependency files |

The local fetch intentionally excludes `reference/assets/`, so it does **not**
back up frozen Linux executables. The existing Sketch5 workspace remains the
runtime artifact store. There is no automatic external backup or invented download
URL for these files. Some older raw runs are local-only. The archive is a durable
source/evidence handoff, not a complete disaster-recovery image of every runtime.

Frozen parent source dependencies are restored at their original paths so they
can be read and compared. Historical builders still require matching binaries or
explicitly rebuilt assets. A rebuild on a different compiler/platform can have a
different hash and timing: give it a new runtime manifest and fresh protocol.
Never rewrite an old locked hash or rerun old scored seeds to make a historical
runner accept a replacement binary.

## Update the handoff deliberately

Fetch remote evidence first, inspect the relevant completed-pair summaries, and
record a cutoff in the status page. `scripts/research_archive.py pack` packages
only local files and does not contact a server or run bots. Prefer a new dated
`--archive` path for a future handoff. Do not modify frozen source/results while
packaging, and do not describe a concurrently running study as complete.
