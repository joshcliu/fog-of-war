# Versioned evidence

`repository-handoff-2026-10-27.json` is the readable index for the latest repository
handoff. Its companion `.json.gz` index and numbered shards preserve exact source,
replay, report and telemetry bytes from the fetched workspace. Use
`python3 scripts/research_archive.py check` or `restore` from the repository root.
See [artifact details](../../docs/artifacts.md) for exclusions and limits.

Other dated JSON/JSON.GZ packages retain their original study-specific formats and
packagers (`benchmarks/package_*_study.py`). They are historical evidence, not new
runs or guaranteed complete confirmations. The [research status](../../docs/research-status.md)
separates diagnostic, safety, screen and stopped results.
